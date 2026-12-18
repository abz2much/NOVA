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


def _mask_address(match: re.Match[str]) -> str:
    token = match.group(0)
    if ":" not in token and "." not in token:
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
    out = _HOSTNAME.sub("[hostname]", out)
    return _ADDRESS_LIKE.sub(_mask_address, out)
