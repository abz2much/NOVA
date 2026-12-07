"""Stable, salted keys for network addresses.

A MAC or IP address never leaves the security readers. Each one becomes a
short keyed hash at once. The salt is per install, so a key means nothing
outside this home.
"""
from __future__ import annotations

import hashlib
import hmac
import re

# Six hex pairs joined by one kind of separator, colon or dash.
_MAC = re.compile(r"[0-9a-f]{2}([:-])(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}")
_LOCAL_BIT = 0x02


def key_for(salt: str, kind: str, value: str) -> str:
    """The key for one address of one kind ("mac", "ip" and so on).

    Do not change this: keys already stored in users' databases depend on
    the exact message, digest and length.
    """
    message = f"{kind}|{str(value).strip().lower()}"
    digest = hmac.new(salt.encode("utf-8"), message.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:16]


def is_randomized_mac(mac: str) -> bool:
    """True for a private (locally administered) MAC, as phones use per network."""
    text = str(mac or "").strip().lower()
    if not _MAC.fullmatch(text):
        return False
    return bool(int(text[:2], 16) & _LOCAL_BIT)
