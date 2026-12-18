"""Mask network addresses in text bound for an AI model.

MAC addresses, IP addresses and local hostnames are swapped for a short
placeholder. Text that only looks like an address, such as a time or a
version number, is left as it is.
"""
from __future__ import annotations

import ipaddress
import re

_MAC = re.compile(
    r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}"
    r"(?![0-9A-Fa-f]|[:-][0-9A-Fa-f])")

_HOSTNAME = re.compile(
    r"(?<![\w.-])(?:[a-z0-9](?:[a-z0-9-]{0,62})\.)+"
    r"(?:localdomain|local|lan|home|internal)(?![\w-]|\.[\w-])",
    re.IGNORECASE)

# Home Assistant entity domains. "zone.home" or "sensor.lan" is an entity id,
# not a host, so a two-part name that starts with one of these is kept.
_ENTITY_DOMAINS = frozenset((
    "ai_task air_quality alarm_control_panel assist_satellite automation "
    "binary_sensor button calendar camera climate conversation counter cover "
    "date datetime device_tracker event fan geo_location group humidifier image "
    "image_processing infrared input_boolean input_button input_datetime "
    "input_number input_select input_text lawn_mower light lock media_player "
    "notify number person radio_frequency remote scene schedule script select "
    "sensor siren stt sun switch text time timer todo tts update vacuum valve "
    "wake_word water_heater weather zone").split())

# A version number ("firmware 1.0.0.12") is not an address.
_VERSION_WORD = re.compile(r"(?i)\b(?:firmware|version|ver|fw|sw)\s*$")

# Anything made of hex digits, colons and dots. Each candidate is checked
# by the ipaddress module, so only a valid address is masked.
_ADDRESS_LIKE = re.compile(r"(?<![\w:.])[0-9A-Fa-f:.]++(?!\w)")

# Documentation ranges. Python calls them private, but they are not on a
# home network, so they are treated as public.
_DOCUMENTATION = tuple(ipaddress.ip_network(n) for n in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32"))


def _classify(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> str:
    if any(ip.version == net.version and ip in net for net in _DOCUMENTATION):
        return "[public ip]"
    if ip.is_private or ip.is_link_local or ip.is_loopback:
        return "[lan ip]"
    return "[public ip]"


def _mask_hostname(match: re.Match[str]) -> str:
    domain, _, rest = match.group(0).partition(".")
    if domain.lower() in _ENTITY_DOMAINS and "." not in rest:
        return match.group(0)
    return "[hostname]"


def _mask_address(match: re.Match[str]) -> str:
    token = match.group(0)
    if ":" not in token and "." not in token:
        return token
    if _VERSION_WORD.search(match.string, 0, match.start()):
        return token
    core = token.rstrip(".")
    tail = token[len(core):]
    try:
        ip = ipaddress.ip_address(core)
    except ValueError:
        host, sep, port = core.rpartition(":")   # an IPv4 address with a port
        if not (sep and port.isdigit() and "." in host and ":" not in host):
            return token
        try:
            ip = ipaddress.IPv4Address(host)
        except ValueError:
            return token
        return f"{_classify(ip)}:{port}{tail}"
    return _classify(ip) + tail


def redact(text: str) -> str:
    """Return the text with MACs, IP addresses and local hostnames masked."""
    if not text:
        return text
    out = _MAC.sub("[mac]", str(text))
    out = _HOSTNAME.sub(_mask_hostname, out)
    out = _ADDRESS_LIKE.sub(_mask_address, out)
    return re.sub(r"\[(\[(?:lan|public) ip\])\]", r"\1", out)   # "[fe80::1]"
