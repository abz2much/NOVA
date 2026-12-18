"""Short, safe error text for the model and the panel.

An exception's own text can carry file paths, host names, library detail or
provider response bodies. What leaves the server is built from the exception
type only, plus three kinds of text that are safe by construction:

- a ProviderError's message (providers/errors.py builds it from the provider
  id, a fixed phrase, the HTTP status and an allow-listed code only);
- a NovaValidationError's message (Nova's own fixed validation text, shown
  in the settings screen);
- with ``keep_ha_text``, a HomeAssistantError's message. Home Assistant's own
  conversation chat log returns that text to the model as ``error_text``, so a
  tool error from Home Assistant reads the same through Nova. Credentials and
  home network addresses in it are hidden first (9.14.0).

The full exception stays in the Home Assistant log.
"""
from __future__ import annotations

import logging
import re

_LOGGER = logging.getLogger(__name__)

_MAX_LEN = 240

# The text that stands in for a hidden secret: the diagnostics scrubber puts
# it where a URL's user:pass@ or a credential-like query value was, and the
# panel shows saved URLs that way. The one copy (8.7.24); nothing that holds
# it is ever a real value, so a write containing it is refused.
REDACTED = "**REDACTED**"

# Values are scrubbed too, whatever their key: credentials embedded in a URL
# (scheme://user:pass@host) and credential-like query parameters.
_URL_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://)[^\s?#]+@")   # to the last @
_SECRET_QUERY = re.compile(
    r"(?i)((?:[?&]|(?<![\w.-]))(?:access_token|api_key|apikey|auth|key|password|pass|pwd|secret|"
    r"sig|signature|token)=)[^&#\s]*")
# A webhook address's path is itself the secret, so in free text (an error, a
# log line) everything after the webhook segment goes: n8n /webhook/<id> and
# /webhook-test/<id>, Home Assistant /api/webhook/<id>, Discord
# /api/webhooks/<id>/<token> and Slack hooks.slack.com/services/<path>.
_WEBHOOK_PATH = re.compile(
    r"(?i)(/webhooks?(?:-test)?/|hooks\.slack\.com/services/)[^\s?#\"'<>]+")


# A token has a digit or is long; "bearer required" is not a token.
_BEARER = re.compile(r"(?i)\b(bearer\s+)(?=[^\s\"']*\d|[^\s\"']{16})[^\s\"']+")
_BASIC = re.compile(r"(?i)\b(basic\s+)[A-Za-z0-9+/]{8,}={0,2}")
_JWT = re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*")


def scrub_secrets(value: str) -> str:
    """The text with credentials hidden: user:pass@ in URLs, credential-like
    query values, webhook ids, bearer and basic credentials and JWTs."""
    value = _URL_USERINFO.sub(r"\1" + REDACTED + "@", value)
    value = _SECRET_QUERY.sub(r"\1" + REDACTED, value)
    value = _WEBHOOK_PATH.sub(r"\1" + REDACTED, value)
    value = _BEARER.sub(r"\1" + REDACTED, value)
    value = _BASIC.sub(r"\1" + REDACTED, value)
    return _JWT.sub(REDACTED, value)


def scrub_for_ai(text: str) -> str:
    """Home Assistant text bound for the model: credentials and home network
    addresses hidden, entity ids kept."""
    from .security.redact import redact
    return redact(scrub_secrets(text))


class NovaValidationError(ValueError):
    """A rejected request, in Nova's own words. Raise it only with fixed text
    Nova wrote (never a path, a URL or text from a library); its message is
    returned to the caller as it is. A ValueError, so existing handlers still
    catch it."""


def _is_ha_error(exc: BaseException) -> bool:
    try:
        from homeassistant.exceptions import HomeAssistantError
    except ImportError:
        return False
    return isinstance(exc, HomeAssistantError)


def safe_error_message(exc: BaseException, *, where: str = "",
                       log: bool = False, keep_ha_text: bool = False) -> str:
    """The text to return for `exc`. With ``log``, the full exception and its
    traceback go to the Home Assistant log first (for callers that do not log
    it themselves). A NovaValidationError is an expected rejection, not a
    failure, so it is never logged."""
    if log and not isinstance(exc, NovaValidationError):
        _LOGGER.warning("Nova: %s failed", where or "request", exc_info=exc)
    from .providers.errors import ProviderError
    name = type(exc).__name__
    if isinstance(exc, NovaValidationError):
        return str(exc)[:_MAX_LEN]
    if isinstance(exc, ProviderError) or (keep_ha_text and _is_ha_error(exc)):
        text = str(exc).strip()
        if text and not isinstance(exc, ProviderError):
            # Home Assistant's text may hold credentials or home addresses: hide
            # them before the cut, so no secret is left half-cut.
            text = scrub_for_ai(text)
        if text:
            return f"{name}: {text}"[:_MAX_LEN]
    return f"{name} (details are in the Home Assistant log)"


def tool_error_text(exc: BaseException, where: str) -> str:
    """The error text for an agent tool reply: logged in full, type name only
    in the reply. A Home Assistant error keeps its own text, which Home
    Assistant's chat log hands the model for any of its own tools too."""
    return safe_error_message(exc, where=where, log=True, keep_ha_text=True)
