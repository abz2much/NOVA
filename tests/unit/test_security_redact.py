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


@pytest.mark.parametrize("text,expected", [
    ("host 192.168.1.20:8123 down", "host [lan ip]:8123 down"),
    ("8.8.8.8:53", "[public ip]:53"),
    ("at 192.168.1.20 now", "at [lan ip] now"),
    ("[fe80::1]:80", "[lan ip]:80"),
    ("Needs 2026.12.2 at 12:30", "Needs 2026.12.2 at 12:30"),
])
def test_ipv4_with_port_is_masked_and_keeps_the_port(load, text, expected):
    assert load("security.redact").redact(text) == expected


@pytest.mark.parametrize("text", [
    "Entity zone.home not found",
    "sensor.lan or switch.internal",
    "for person.home and camera.local",
])
def test_entity_ids_are_not_taken_for_hostnames(load, text):
    assert load("security.redact").redact(text) == text


@pytest.mark.parametrize("text", [
    "firmware 1.0.0.12 is old", "Version 10.2.3.4", "fw 1.2.3.4", "v1.0.0.12",
])
def test_a_four_part_version_is_not_taken_for_an_address(load, text):
    assert load("security.redact").redact(text) == text
