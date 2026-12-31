"""Diagnostics: the infrastructure audit, the fault history, and the file
behind the integration page's "Download diagnostics" button.

async_get_config_entry_diagnostics is what Home Assistant calls for that
button; without it the download fails with "File wasn't available on
site". Everything in the file has credentials taken out, settings show only
values known to be safe, and people, their trackers, calendars and places
become numbered labels.
"""
from __future__ import annotations

import logging
import re

from ..safe_errors import REDACTED, scrub_secrets as _scrub_text

from .fault_log import FaultLog
from .monitor import Finding, InfrastructureTriage
from .service_health import run_service_health

__all__ = ["InfrastructureTriage", "Finding", "FaultLog",
           "run_service_health", "async_get_config_entry_diagnostics"]

_LOGGER = logging.getLogger(__name__)

# Config keys whose values must be stripped from any diagnostics dump.
_REDACT_KEYS = {
    "api_key", "groq_api_key", "gemini_api_key", "anthropic_api_key",
    "openai_api_key", "custom_api_key", "ollama_api_key",  # Phase 2, v7.107.0
    "llm_api_key", "token", "access_token", "refresh_token",
    "client_secret", "client_id", "password", "secret", "notify_service",
    "notify_services",
    "floor_plan_address", "imap_user",
    "webhook",   # a webhook URL's path is itself the secret (n8n_webhook_base_url)
    "hazard_lat", "hazard_lon", "hazard_counties", "hazard_cap_area",   # where the home is
    "person_honorifics", "voice_id_hidden_people",                      # who lives there
}

# Settings that hold text or a list and are safe to show: fixed choices, provider
# and model names, engines. Switches and numbers are always shown. Anything else
# is hidden, so a new setting stays private until it is added here.
_SHOWN_SETTINGS = {
    "ui_language", "ui_theme", "output_language", "provider", "embed_model",
    "energy_agency", "energy_battery_mode", "energy_hot_water_overnight",
    "energy_heat_pump_overnight", "energy_sun_order", "floor_plan_units",
    "garage_mode", "basement_mode", "hazard_source", "hazard_push_level",
    "hazard_speak_level", "hazard_night_speak_level", "recognition_source",
    "voice_recognition_source", "search_backend", "sleep_override",
    "voice_confirm_mode", "disabled_sentinel_rules", "security_checks_off",
    "tts_engine", "tts_premium_engine", "stt_engine",
    "llm_provider", "model", "classifier_provider", "classifier_model",
    "reasoning_provider", "reasoning_model", "review_provider", "review_model",
    "vision_provider", "vision_model", "camera_reasoning_provider",
    "camera_reasoning_model", "suggestion_review_provider", "suggestion_review_model",
}
_UNSET: tuple = (None, "", "[]", "{}", [], {})

# Domains whose entities say who lives here, where they go or what they do.
_PRIVATE_DOMAINS = ("person", "device_tracker", "calendar", "zone")

# Log lines that quote what somebody said or typed, Nova's answer to it, what a
# camera saw or when people come and go: the part that says what the line is,
# then the words, then the device it came from.
_QUOTED = re.compile(
    r"^(ENTRY text=|handled: |LLM down — local salvage: |LLM needed \([^)]*\): "
    r"|ignored ambient input: |web research |visual query on |document search "
    r"|mode → \S+ (?=\()|Intrusion called off by user \(false alarm\): "
    r"|Goal created from panel: |accepted \S+ by \S+ on [^:]*: |anticipation: "
    r"|document uploaded: |document removed: "
    r"|(?!.* package-monitor \[).+? \[[^\]]*\](?: ⚠NOTABLE)?: )"
    r".*?( device=\S*)?$", re.DOTALL)

# Values are scrubbed too, whatever their key, by safe_errors.scrub_secrets.


def _err(exc: BaseException) -> str:
    """An error line for the dump: the exception type and text, with credentials
    scrubbed. Diagnostics is for the owner, so the detail stays (unlike
    safe_errors.safe_error_message, which is for the model and the panel)."""
    try:
        return _scrub_text(f"{type(exc).__name__}: {exc}")[:200]
    except Exception:
        return type(exc).__name__


def _redact(obj):
    """A copy with every value under a sensitive key replaced and credentials
    scrubbed out of every other string, at any depth. Never raises."""
    try:
        if isinstance(obj, dict):
            clean = {}
            for key, value in obj.items():
                lowered = str(key).lower()
                if any(word in lowered for word in _REDACT_KEYS):
                    clean[key] = value if value in (None, "") else REDACTED
                else:
                    clean[key] = _redact(value)
            return clean
        if isinstance(obj, (list, tuple)):
            return [_redact(item) for item in obj]
        return _scrub_text(obj) if isinstance(obj, str) else obj
    except Exception:
        return "**redaction-error**"


def _settings(saved: dict) -> dict:
    """Saved settings with only the values known to be safe shown."""
    from ..settings_schema import NUMBER, SETTINGS

    def safe(key, value) -> bool:
        return (value in _UNSET or isinstance(value, (bool, int, float))
                or key in _SHOWN_SETTINGS
                or (key in SETTINGS and SETTINGS[key].kind == NUMBER))
    return {key: value if safe(key, value) else REDACTED
            for key, value in _redact(saved).items()}


async def _labels(hass) -> dict:
    """{name or entity id in lower case: label} for everyone and everywhere the
    file could name, such as "sam" and "person.sam": "person_1"."""
    found: dict = {}
    count: dict = {}

    def add(kind: str, *names) -> None:
        known = {str(name).strip().lower() for name in names if name} - {"", "home"}
        if known - set(found):
            count[kind] = count.get(kind, 0) + 1
            for name in known:
                found.setdefault(name, f"{kind}_{count[kind]}")

    def person(*names) -> None:
        # A first name alone is as telling as the whole name.
        add("person", *names, *(word for name in names if name
                                for word in str(name).split() if len(word) > 2))
    try:
        for domain in _PRIVATE_DOMAINS:
            for state in hass.states.async_all(domain):
                names = (state.entity_id, state.entity_id.split(".", 1)[1],
                         state.attributes.get("friendly_name"))
                person(*names) if domain == "person" else add(domain, *names)
        from .. import face_roster
        for name in face_roster.names():
            person(name)
        for user in await hass.auth.async_get_users():
            if not user.system_generated:
                add("user", user.name)
    except Exception as exc:
        _LOGGER.debug("diagnostics: some names could not be read: %s", exc)
    return found


def _with_labels(obj, labels: dict):
    """A copy with every name in ``labels`` replaced, in text and in entity ids
    used as keys. "_" ends a name too, so light.sam_lamp loses the "sam"."""
    if not labels:
        return obj
    names = re.compile(
        r"(?<![^\W_])(?:" + "|".join(re.escape(name) for name in
                                    sorted(labels, key=len, reverse=True))
        + r")(?![^\W_])", re.IGNORECASE)

    def text(value: str) -> str:
        return names.sub(lambda hit: labels.get(hit.group(0).lower(), REDACTED), value)

    def walk(value):
        if isinstance(value, dict):
            return {text(key) if "." in str(key) else key: walk(item)
                    for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [walk(item) for item in value]
        return text(value) if isinstance(value, str) else value
    return walk(obj)


def _redact_log(entries: list) -> list:
    """Log entries with the words people said taken out, then redacted."""
    return _redact([{**entry, "msg": _QUOTED.sub(rf"\1{REDACTED}\2", str(entry.get("msg", "")))}
                    for entry in entries])


def _fill(diag: dict, key: str, failed_key: str, read) -> None:
    """``diag[key] = read()``, or the scrubbed error under ``failed_key``."""
    try:
        diag[key] = read()
    except Exception as exc:
        diag[failed_key] = _err(exc)


def _domain_counts(hass) -> dict:
    # Counts per domain only: entity ids could give away the home's layout.
    counts: dict = {}
    for st in hass.states.async_all():
        domain = st.entity_id.split(".", 1)[0]
        counts[domain] = counts.get(domain, 0) + 1
    return counts


# The local loops and stores, so their size and health show without a live
# session. Database health is in service_health already; probing it here
# would apply the schema, which diagnostics must never do.
_SUBSYSTEMS = (("cognition", "stats"), ("decision_record", "stats"),
               ("intrusion", "status"), ("reasoning_cache", "stats"))


def _collect_subsystems() -> dict:
    import importlib
    found: dict = {}
    for module_name, reader in _SUBSYSTEMS:
        try:
            module = importlib.import_module(f"..{module_name}", __package__)
            found[module_name] = _redact(getattr(module, reader)())
        except Exception as exc:
            found[module_name] = {"error": _err(exc)}
    return found


def _audio_routing(hass) -> dict:
    """Each satellite's paired speaker with whether it can be reached now,
    and the TTS engines in use, so "no audible reply" can be traced from the
    file (the pairings themselves are in the config above)."""
    import json
    from .. import nova_config, tts_helper
    cfg = nova_config.get_all()
    raw = cfg.get("satellite_pairings")
    pairings = (json.loads(raw) if isinstance(raw, str) else raw) or {}
    paired = {}
    for satellite, speaker in pairings.items():
        st = hass.states.get(speaker) if speaker else None
        paired[satellite] = {
            "speaker": speaker,
            "state": st.state if st else "missing",
            "reachable": bool(st and st.state not in ("unavailable", "unknown")),
        }
    return {"pairings": paired, "tts": {
        "reply_engine": tts_helper.find_best_tts_entity(hass),
        "premium_engine": tts_helper.find_premium_tts_entity(hass),
        "tts_engine_option": cfg.get("tts_engine"),
        "premium_contexts": cfg.get("tts_premium_contexts"),
    }}


async def async_get_config_entry_diagnostics(hass, entry) -> dict:
    """The "Download diagnostics" file: the entry and Nova's own config,
    service health, the cognitive core and connectivity, entity counts,
    subsystem stats, audio routing and the recent logs, all redacted and with
    names replaced by labels.
    Never raises: a section that fails is replaced by its error, so a file
    always comes out."""
    diag: dict = {"integration": "nova"}
    try:
        diag["version"] = getattr(entry, "version", None)
        from ..const import DOMAIN
        diag["domain"] = DOMAIN
    except Exception:
        pass

    try:
        data = dict(getattr(entry, "data", {}) or {})
        options = dict(getattr(entry, "options", {}) or {})
        diag["entry_data"], diag["entry_options"] = _settings(data), _settings(options)
    except Exception as exc:
        diag["config_error"] = _err(exc)

    def live_config():
        from .. import nova_config
        return _settings(nova_config.get_all())
    _fill(diag, "nova_config", "nova_config_error", live_config)

    try:
        diag["service_health"] = _redact(await run_service_health(hass))
    except Exception as exc:
        diag["service_health_error"] = _err(exc)

    try:
        from .. import cognitive_core
        core = getattr(cognitive_core, "_CORE", None)
        if core and hasattr(core, "status"):
            diag["cognitive"] = _redact(core.status())
    except Exception as exc:
        diag["cognitive_error"] = _err(exc)

    def connectivity_status():
        from .. import connectivity
        return _redact(connectivity.status())
    _fill(diag, "connectivity", "connectivity_error", connectivity_status)

    try:
        counts = _domain_counts(hass)
        diag["entity_domain_counts"], diag["entity_total"] = counts, sum(counts.values())
    except Exception as exc:
        diag["entity_count_error"] = _err(exc)

    diag["subsystems"] = await hass.async_add_executor_job(_collect_subsystems)
    _fill(diag, "audio_routing", "audio_routing_error", lambda: _audio_routing(hass))

    # The recent log includes where each spoken reply went; the conversation
    # log keeps those lines even when observer noise has flushed the main log.
    def recent_log():
        from ..websocket import recent_debug_log
        return _redact_log(recent_debug_log(150))
    _fill(diag, "recent_log", "recent_log_error", recent_log)

    def conversation_log():
        from ..websocket import recent_conversation_log
        return _redact_log(recent_conversation_log(80))
    _fill(diag, "conversation_log", "conversation_log_error", conversation_log)
    return _with_labels(diag, await _labels(hass))
