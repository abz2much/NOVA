"""The "Download diagnostics" file for Nova's config entry (v6.70.2).

What matters most is redaction: no API key, token, password or street
address may reach the file, at any depth, whether it sits under a sensitive
key or inside a URL. The entry point must also never raise, so the download
always produces a file.
"""
import importlib
import json
import types

import pytest

HIDDEN = "**REDACTED**"


@pytest.fixture
def diag():
    # diagnostics is a package; importing it through the jc stand-in package
    # keeps its relative imports (safe_errors, monitor, ...) pointing at the
    # same shared modules the other tests use
    return importlib.import_module("jc.diagnostics")


# ── redaction by key ────────────────────────────────────────────────────────

@pytest.mark.parametrize("key", [
    "groq_api_key", "gemini_api_key", "anthropic_api_key", "refresh_token",
    "client_secret", "password", "floor_plan_address", "imap_user",
    "notify_service", "voice_id_token", "voice_id_token_discovered_sha256",
    "GROQ_API_KEY",            # key case does not matter
    "backup_password_hint",    # a sensitive word inside a longer key
    # where the home is
    "hazard_lat", "hazard_lon", "hazard_counties", "hazard_cap_area_codes",
    "hazard_cap_area_names",
    # who lives there
    "person_honorifics", "voice_id_hidden_people",
])
def test_sensitive_keys_are_hidden(diag, key):
    assert diag._redact({key: "value-to-hide"}) == {key: HIDDEN}


def test_nested_keys_hidden_and_plain_values_kept(diag):
    out = diag._redact({
        "groq_api_key": "gsk_secret123",
        "honorific": "sir",
        "nested": {"anthropic_api_key": "sk-ant-xxx", "banter_level": 2},
    })
    assert out == {"groq_api_key": HIDDEN, "honorific": "sir",
                   "nested": {"anthropic_api_key": HIDDEN, "banter_level": 2}}


def test_every_credential_style_key_in_one_map(diag):
    src = {"refresh_token": "1//xxx", "floor_plan_address": "1 Example Road",
           "client_secret": "shh", "password": "hunter2"}
    assert diag._redact(src) == dict.fromkeys(src, HIDDEN)


@pytest.mark.parametrize("empty", ["", None])
def test_unset_sensitive_values_stay_as_they_are(diag, empty):
    # nothing to hide, and showing it was unset helps the reader
    assert diag._redact({"api_key": empty}) == {"api_key": empty}


def test_lists_and_tuples_are_walked(diag):
    out = diag._redact({"items": [{"api_key": "x"}, {"name": "ok"}],
                        "pair": ({"token": "t"}, "plain")})
    assert out == {"items": [{"api_key": HIDDEN}, {"name": "ok"}],
                   "pair": [{"token": HIDDEN}, "plain"]}


def test_redaction_copies_rather_than_edits(diag):
    src = {"api_key": "k", "inner": {"token": "t"}}
    diag._redact(src)
    assert src == {"api_key": "k", "inner": {"token": "t"}}


# ── odd input never raises ──────────────────────────────────────────────────

def test_unknown_objects_pass_through(diag):
    class Opaque:
        def __iter__(self):
            raise RuntimeError("nope")
    thing = Opaque()
    assert diag._redact(thing) is thing


def test_a_map_that_breaks_while_read_gives_a_marker(diag):
    class Broken(dict):
        def items(self):
            raise RuntimeError("nope")
    assert diag._redact(Broken(a=1)) == "**redaction-error**"


@pytest.mark.parametrize("value", [3, 2.5, True, None])
def test_scalars_untouched(diag, value):
    assert diag._redact(value) is value


# ── values scrubbed whatever their key (v8.7.4) ─────────────────────────────

@pytest.mark.parametrize("raw, scrubbed", [
    ("http://nova:pa55word@10.0.0.5:11434", "http://**REDACTED**@10.0.0.5:11434"),
    ("https://search.example/?q=x&token=abc123&lang=en",
     "https://search.example/?q=x&token=**REDACTED**&lang=en"),
    ("https://u@host.example/api?api_key=sk-1",
     "https://**REDACTED**@host.example/api?api_key=**REDACTED**"),
    ("https://n8n.example/webhook/0f3c", "https://n8n.example/webhook/**REDACTED**"),
])
def test_credentials_inside_strings(diag, raw, scrubbed):
    assert diag._redact({"some_url": raw}) == {"some_url": scrubbed}
    assert diag._redact([raw]) == [scrubbed]


def test_no_secret_survives_a_mixed_map(diag):
    dumped = str(diag._redact({
        "ollama_base_url": "http://nova:pa55word@10.0.0.5:11434",
        "searxng_url": "https://search.example/?q=x&token=abc123&lang=en",
        "nested": ["https://u@host.example/api?api_key=sk-1"],
    }))
    for secret in ("pa55word", "abc123", "sk-1"):
        assert secret not in dumped


def test_plain_urls_and_text_are_left_alone(diag):
    src = {"ollama_base_url": "http://10.0.0.5:11434",
           "searxng_url": "https://search.example/?q=monkey&keyboard=1",
           "honorific": "sir", "note": "mail me at a@b.example"}
    assert diag._redact(src) == src


def test_webhook_key_hides_the_whole_value(diag):
    out = diag._redact({"n8n_webhook_base_url": "https://n8n.example/webhook/0f3c"})
    assert out == {"n8n_webhook_base_url": HIDDEN}


# ── the entry point Home Assistant calls ────────────────────────────────────

def _entry(**fields):
    base = dict(version=1, data={"groq_api_key": "gsk_leak", "honorific": "sir"},
                options={"gemini_api_key": "leak2", "banter_level": 2})
    base.update(fields)
    return types.SimpleNamespace(**base)


async def test_dump_holds_the_entry_redacted(diag, fake_hass):
    out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry())
    assert isinstance(out, dict)
    assert out["integration"] == "nova"
    assert out["domain"] == "nova"
    assert out["version"] == 1
    assert out["entry_data"] == {"groq_api_key": HIDDEN, "honorific": HIDDEN}
    assert out["entry_options"] == {"gemini_api_key": HIDDEN, "banter_level": 2}
    text = json.dumps(out, default=str)
    assert "gsk_leak" not in text and "leak2" not in text


async def test_dump_counts_entities_by_domain_only(diag, fake_hass):
    for eid in ("light.kitchen", "light.hall", "sensor.outside_temp"):
        fake_hass.states.set(eid, "on")
    out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry())
    assert out["entity_domain_counts"] == {"light": 2, "sensor": 1}
    assert out["entity_total"] == 3
    # the ids themselves would describe the home's layout
    assert "light.kitchen" not in json.dumps(out["entity_domain_counts"])


async def test_unreadable_entry_still_gives_a_file(diag, fake_hass):
    class BadEntry:
        version = 2

        @property
        def data(self):
            raise RuntimeError("entry store is broken")
    out = await diag.async_get_config_entry_diagnostics(fake_hass, BadEntry())
    assert out["integration"] == "nova"
    assert out["config_error"].startswith("RuntimeError: entry store is broken")
    assert "entry_data" not in out


@pytest.mark.parametrize("line, shown", [
    ("ENTRY text='it's my secret' device=abc", f"ENTRY text={HIDDEN} device=abc"),
    ("ENTRY text='it's my secret' device=None", f"ENTRY text={HIDDEN} device=None"),
    ("handled: my secret", f"handled: {HIDDEN}"),
    ("LLM down — local salvage: my secret", f"LLM down — local salvage: {HIDDEN}"),
    ("LLM needed (complexity=3): my secret", f"LLM needed (complexity=3): {HIDDEN}"),
    ("ignored ambient input: 'my secret'", f"ignored ambient input: {HIDDEN}"),
    ("web research 'my secret' via searxng", f"web research {HIDDEN}"),
    ("visual query on Porch: my secret", f"visual query on {HIDDEN}"),
    ("visual query on Door: left: my secret", f"visual query on {HIDDEN}"),
    ("document search 'my secret' → 3 hits (keyword)", f"document search {HIDDEN}"),
    ("mode → vacation (my secret)", f"mode → vacation {HIDDEN}"),
    ("mode → vacation", "mode → vacation"),
    ("Intrusion called off by user (false alarm): my secret",
     f"Intrusion called off by user (false alarm): {HIDDEN}"),
    ("Goal created from panel: my secret", f"Goal created from panel: {HIDDEN}"),
    ("accepted offer-1 by unknown on abc: Done, my secret.",
     f"accepted offer-1 by unknown on abc: {HIDDEN}"),
    ("anticipation: Sam usually leaves about now", f"anticipation: {HIDDEN}"),
    ("Porch [person]: a man in a red coat", f"Porch [person]: {HIDDEN}"),
    ("Porch [person] ⚠NOTABLE: a man in a red coat", f"Porch [person] ⚠NOTABLE: {HIDDEN}"),
    ("camera.porch package-monitor [ai]: arrived []", "camera.porch package-monitor [ai]: arrived []"),
    ("document uploaded: my secret.pdf (3 chunks)", f"document uploaded: {HIDDEN}"),
    ("document removed: my secret.pdf", f"document removed: {HIDDEN}"),
    # what the log is there for stays
    ("→ Cast media_player.hall via tts.piper", "→ Cast media_player.hall via tts.piper"),
])
async def test_logs_never_hold_what_people_said(diag, fake_hass, monkeypatch, line, shown):
    import sys
    entry = {"date": "2026-01-01", "ts": "10:00:00", "cat": "CONV", "msg": line}
    log = types.ModuleType("jc.websocket")
    log.recent_debug_log = log.recent_conversation_log = lambda n: [entry]
    monkeypatch.setitem(sys.modules, "jc.websocket", log)
    out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry())
    assert out["recent_log"][0]["msg"] == shown
    assert out["conversation_log"][0]["msg"] == shown


# ── settings: only values known to be safe are shown (12.0.0) ───────────────

@pytest.mark.parametrize("key, value", [
    ("doorbell_enabled", True), ("banter_level", 2), ("banter_level", "2"),
    ("llm_provider", "groq"), ("vision_model", "some-model"), ("output_language", "de"),
    ("departure_excluded_calendars", []), ("departure_excluded_calendars", "[]"),
    ("some_new_key", None),
])
async def test_safe_settings_are_shown(diag, fake_hass, key, value):
    out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry(options={key: value}))
    assert out["entry_options"] == {key: value}


@pytest.mark.parametrize("key, value", [
    ("departure_excluded_calendars", ["calendar.sam"]),
    ("departure_origin_entity", "device_tracker.sam_phone"),
    ("custom_modes", '{"sam asleep": {}}'),
    ("ollama_base_url", "http://sam-home.example:11434"),
    ("hazard_lat", 1.5),
    # a setting nobody has judged yet stays hidden
    ("some_new_key", "Sam"),
])
async def test_settings_that_could_name_somebody_are_hidden(diag, fake_hass, key, value):
    out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry(options={key: value}))
    assert out["entry_options"] == {key: HIDDEN}


# ── people, trackers, calendars and places become numbered labels (12.0.0) ──

@pytest.fixture
def named_log(diag, fake_hass, monkeypatch):
    """The first log line of a download from a home with one of each."""
    import sys

    async def read(line):
        for eid, name in (("person.sam_smith", "Sam Smith"), ("device_tracker.pixel_9", "Pixel 9"),
                          ("calendar.football", "Football"), ("zone.home", "Home"),
                          ("zone.high_school", "High School")):
            fake_hass.states.set(eid, "on", friendly_name=name)

        async def users():
            return [types.SimpleNamespace(name="Alex Jones", system_generated=False),
                    types.SimpleNamespace(name="Supervisor", system_generated=True)]
        fake_hass.auth = types.SimpleNamespace(async_get_users=users)
        log = types.ModuleType("jc.websocket")
        log.recent_debug_log = log.recent_conversation_log = lambda n: [{"cat": "GATE", "msg": line}]
        monkeypatch.setitem(sys.modules, "jc.websocket", log)
        out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry())
        return out["recent_log"][0]["msg"]
    return read


@pytest.mark.parametrize("line, shown", [
    ("person.sam_smith came in", "person_1 came in"),
    ("Sam Smith came in", "person_1 came in"),
    ("Sam's lamp and SMITH", "person_1's lamp and person_1"),
    ("light.sam_s_lamp is on", "light.person_1_s_lamp is on"),
    ("device_tracker.pixel_9 moved, Pixel 9 moved", "device_tracker_1 moved, device_tracker_1 moved"),
    ("Football at 5", "calendar_1 at 5"),
    ("left High School", "left zone_2"),   # zone.home is zone_1
    ("asked by Alex Jones", "asked by user_1"),
    # ordinary words stay
    ("nobody is home, same samples, Supervisor up", "nobody is home, same samples, Supervisor up"),
])
async def test_names_become_labels(named_log, line, shown):
    assert await named_log(line) == shown


async def test_names_from_the_face_roster_become_labels(diag, named_log, monkeypatch):
    roster = importlib.import_module("jc.face_roster")
    monkeypatch.setattr(roster, "_NAMES", {"robin": "Robin"})
    assert await named_log("Robin at the door") == "person_2 at the door"


async def test_entity_ids_used_as_keys_become_labels(diag, fake_hass, monkeypatch):
    fake_hass.states.set("person.sam", "home", friendly_name="Sam")
    monkeypatch.setattr(diag, "_audio_routing",
                        lambda _hass: {"pairings": {"assist_satellite.sam_room": {}}})
    out = await diag.async_get_config_entry_diagnostics(fake_hass, _entry())
    assert out["audio_routing"] == {"pairings": {"assist_satellite.person_1_room": {}}}


def test_entry_point_is_exported(diag):
    assert callable(diag.async_get_config_entry_diagnostics)
    assert "async_get_config_entry_diagnostics" in diag.__all__
