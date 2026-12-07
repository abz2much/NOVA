"""Security watch: addresses never reach a model."""
import pytest


@pytest.mark.parametrize("text,expected", [
    ("client AA:BB:CC:DD:EE:01 joined", "client [mac] joined"),
    ("aa-bb-cc-dd-ee-01", "[mac]"),
    ("from 192.168.1.20 and 10.0.4.7", "from [lan ip] and [lan ip]"),
    ("WAN 203.0.113.7", "WAN [public ip]"),
    ("v6 fe80::1c2b:3a4d:5e6f:7a8b", "v6 [lan ip]"),
    ("v6 2001:db8::1", "v6 [public ip]"),
    ("printer.local and nas.lan, router.home", "[hostname] and [hostname], [hostname]"),
    ("Front door lock is offline", "Front door lock is offline"),
    ("version 9.2.0 at 12:30", "version 9.2.0 at 12:30"),
])
def test_redact_masks(load, text, expected):
    assert load("security.redact").redact(text) == expected
