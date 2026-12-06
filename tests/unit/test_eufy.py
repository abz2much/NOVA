"""Tests for eufy.py — Eufy Security native-sensor discovery. Discovery is
unique_id-based (immutable) rather than entity_id-based (renameable), mirrored
here against real unique_id strings pulled from a live eufy_security install
(see camera.py's _nest_device_to_camera for the equivalent Nest pattern this
was modeled on)."""
import sys
import types

import pytest


class _Entry:
    def __init__(self, entity_id, platform, device_id, unique_id):
        self.entity_id = entity_id
        self.platform = platform
        self.device_id = device_id
        self.unique_id = unique_id
        self.domain = entity_id.split(".", 1)[0]


class _Registry:
    def __init__(self, entries):
        self.entities = {e.entity_id: e for e in entries}

    def async_get(self, entity_id):
        return self.entities.get(entity_id)


DEVICE = "e64f3b6aeec4e94fa8c46f473f2fe223"
SERIAL = "T0000000000000000"


def _uid(role: str) -> str:
    return f"eufy_security_{SERIAL}_device_{role}"


# The real sibling family on one eufy_security doorbell, exactly as returned
# by HA's entity registry (verified live, not guessed).
FRONT_DOOR_BELL_FAMILY = [
    _Entry("camera.front_door_bell", "eufy_security", DEVICE, _uid("camera")),
    _Entry("binary_sensor.front_door_bell_ringing", "eufy_security", DEVICE, _uid("ringing")),
    _Entry("binary_sensor.front_door_bell_person_detected", "eufy_security", DEVICE, _uid("personDetected")),
    _Entry("binary_sensor.front_door_bell_stranger_person_detected", "eufy_security", DEVICE, _uid("strangerPersonDetected")),
    _Entry("binary_sensor.front_door_bell_identity_person_detected", "eufy_security", DEVICE, _uid("identityPersonDetected")),
    _Entry("binary_sensor.front_door_bell_pet_detected", "eufy_security", DEVICE, _uid("petDetected")),
    _Entry("binary_sensor.front_door_bell_crying_detected", "eufy_security", DEVICE, _uid("cryingDetected")),
    _Entry("binary_sensor.front_door_bell_sound_detected", "eufy_security", DEVICE, _uid("soundDetected")),
    _Entry("binary_sensor.front_door_bell_package_delivered", "eufy_security", DEVICE, _uid("packageDelivered")),
    _Entry("binary_sensor.front_door_bell_package_stranded", "eufy_security", DEVICE, _uid("packageStranded")),
    _Entry("binary_sensor.front_door_bell_package_taken", "eufy_security", DEVICE, _uid("packageTaken")),
    _Entry("binary_sensor.front_door_bell_snooze", "eufy_security", DEVICE, _uid("snooze")),
    _Entry("binary_sensor.front_door_bell_debug_device", "eufy_security", DEVICE, f"eufy_security_{SERIAL}_debug"),
    _Entry("image.front_door_bell_event_image", "eufy_security", DEVICE, _uid("camera")),
]


@pytest.fixture
def eufy(load, monkeypatch):
    helpers = sys.modules.get("homeassistant.helpers") or types.ModuleType("homeassistant.helpers")
    er_mod = types.ModuleType("homeassistant.helpers.entity_registry")
    monkeypatch.setitem(sys.modules, "homeassistant.helpers", helpers)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", er_mod)
    monkeypatch.setattr(helpers, "entity_registry", er_mod, raising=False)
    mod = load("eufy")
    mod._er_mod = er_mod  # stash so tests can set async_get per-scenario
    return mod


def _set_registry(eufy_mod, entries):
    eufy_mod._er_mod.async_get = lambda hass: _Registry(entries)


# ── _role_for_unique_id ──────────────────────────────────────────────────────

@pytest.mark.parametrize("suffix,expected", [
    ("ringing", "ringing"),
    ("strangerPersonDetected", "stranger"),
    ("identityPersonDetected", "identity"),
    ("personDetected", "person"),
    ("petDetected", "pet"),
    ("cryingDetected", "crying"),
    ("soundDetected", "sound"),
    ("packageDelivered", "package_delivered"),
    ("packageStranded", "package_stranded"),
    ("packageTaken", "package_taken"),
    ("snooze", "snooze"),
    ("motionDetectionTypeVehicle", "vehicle"),
])
def test_role_for_unique_id_matches_every_known_suffix(eufy, suffix, expected):
    assert eufy._role_for_unique_id(_uid(suffix)) == expected


# ── anker_eufy_integration: unique_id is "<serial>_<role>" (snake case) ───────

ANKER = "anker_eufy_integration"
ANKER_SERIAL = "T8214000000000AA"
ANKER_DEVICE = "anker-doorbell-device"


def _auid(role: str, serial: str = ANKER_SERIAL) -> str:
    return f"{serial}_{role}"


@pytest.mark.parametrize("suffix,expected", [
    ("doorbell", "ringing"),
    # A short on/off pulse with no kind or name; the detection event carries
    # both, so Nova reads that instead.
    ("person_detected", None),
    ("detection", "detection"),
    ("pet_detected", "pet"),
    ("vehicle_detected", "vehicle"),
    ("package_delivered", "package_delivered"),
    ("package_stranded", "package_stranded"),
    ("package_taken", "package_taken"),
    ("last_event", "event_image"),
    # Siblings Nova has no role for.
    ("motion_detected", None),
    ("camera", None),
    ("main_lens", None),
    ("preset_0_image", None),
    ("device_packages_guard_switch", None),
])
def test_role_for_unique_id_anker(eufy, suffix, expected):
    assert eufy._role_for_unique_id(_auid(suffix), ANKER) == expected


# The doorbell family as the anker_eufy_integration registers it (shape taken
# from a live install, serial made up). Two cameras sit on the one device.
ANKER_DOORBELL_FAMILY = [
    _Entry("camera.front_door_bell", ANKER, ANKER_DEVICE, _auid("camera")),
    _Entry("camera.front_door_bell_main_lens", ANKER, ANKER_DEVICE, _auid("main_lens")),
    _Entry("event.front_door_bell_doorbell", ANKER, ANKER_DEVICE, _auid("doorbell")),
    _Entry("event.front_door_bell_detection", ANKER, ANKER_DEVICE, _auid("detection")),
    _Entry("binary_sensor.front_door_bell_motion", ANKER, ANKER_DEVICE, _auid("motion_detected")),
    _Entry("binary_sensor.front_door_bell_person", ANKER, ANKER_DEVICE, _auid("person_detected")),
    _Entry("binary_sensor.front_door_bell_pet", ANKER, ANKER_DEVICE, _auid("pet_detected")),
    _Entry("binary_sensor.front_door_bell_vehicle", ANKER, ANKER_DEVICE, _auid("vehicle_detected")),
    _Entry("binary_sensor.front_door_bell_package_delivered", ANKER, ANKER_DEVICE, _auid("package_delivered")),
    _Entry("binary_sensor.front_door_bell_package_stranded", ANKER, ANKER_DEVICE, _auid("package_stranded")),
    _Entry("binary_sensor.front_door_bell_package_taken", ANKER, ANKER_DEVICE, _auid("package_taken")),
    _Entry("sensor.front_door_bell_last_visitor", ANKER, ANKER_DEVICE, _auid("last_visitor")),
    _Entry("image.front_door_bell_last_event", ANKER, ANKER_DEVICE, _auid("last_event")),
]

ANKER_DOORBELL_ROLES = {
    "ringing": "event.front_door_bell_doorbell",
    "detection": "event.front_door_bell_detection",
    "pet": "binary_sensor.front_door_bell_pet",
    "vehicle": "binary_sensor.front_door_bell_vehicle",
    "package_delivered": "binary_sensor.front_door_bell_package_delivered",
    "package_stranded": "binary_sensor.front_door_bell_package_stranded",
    "package_taken": "binary_sensor.front_door_bell_package_taken",
    "event_image": "image.front_door_bell_last_event",
}


@pytest.mark.parametrize("camera", ["camera.front_door_bell", "camera.front_door_bell_main_lens"])
def test_discover_roles_maps_the_anker_doorbell_family(eufy, fake_hass, camera):
    _set_registry(eufy, ANKER_DOORBELL_FAMILY)
    assert eufy.discover_roles(fake_hass, camera) == ANKER_DOORBELL_ROLES


def test_discover_roles_anker_event_image_is_the_last_event_not_a_preset(eufy, fake_hass):
    # A pan/tilt camera also has preset images on its device; registry order
    # puts one first. Only the last-event image is the frame of the event.
    dev = "anker-front-cam"
    family = [
        _Entry("camera.front", ANKER, dev, _auid("camera", "T8170000000000BB")),
        _Entry("image.front_preset_0_image", ANKER, dev, _auid("preset_0_image", "T8170000000000BB")),
        _Entry("image.front_last_event", ANKER, dev, _auid("last_event", "T8170000000000BB")),
    ]
    _set_registry(eufy, family)
    assert eufy.discover_roles(fake_hass, "camera.front")["event_image"] == "image.front_last_event"


def test_discover_roles_does_not_mix_the_two_integrations_on_one_device(eufy, fake_hass):
    # A device set up through both integrations: each camera only gets its
    # own integration's siblings.
    mixed = ANKER_DOORBELL_FAMILY + [
        _Entry("binary_sensor.old_ringing", "eufy_security", ANKER_DEVICE, _uid("ringing")),
    ]
    _set_registry(eufy, mixed)
    roles = eufy.discover_roles(fake_hass, "camera.front_door_bell")
    assert roles["ringing"] == "event.front_door_bell_doorbell"


@pytest.mark.parametrize("order", [
    ["camera.front_door_bell", "camera.front_door_bell_main_lens"],
    ["camera.front_door_bell_main_lens", "camera.front_door_bell"],
])
def test_all_camera_roles_keeps_one_camera_per_device_preferring_the_main_lens(eufy, fake_hass, monkeypatch, order):
    # Both doorbell cameras share every sensor. Watching both would map each
    # sensor twice; the main lens is the one Nova reacts with.
    _set_registry(eufy, ANKER_DOORBELL_FAMILY)
    camera_stub = types.SimpleNamespace(active_cameras=lambda hass: order)
    monkeypatch.setitem(sys.modules, "jc.camera", camera_stub)
    assert eufy.all_camera_roles(fake_hass) == {"camera.front_door_bell_main_lens": ANKER_DOORBELL_ROLES}


# ── event_press: an event entity's new timestamp is a press ─────────────────

NOW = "2026-11-30T18:00:00+00:00"
PREV = "2026-11-30T17:00:00+00:00"


def _st(value):
    return None if value is None else types.SimpleNamespace(state=value)


@pytest.mark.parametrize("old,new,expected", [
    (PREV, "2026-11-30T17:59:58+00:00", True),        # a real press
    ("unknown", "2026-11-30T17:59:58+00:00", True),   # first press ever
    (None, "2026-11-30T17:59:58+00:00", False),       # entity added: startup, rename
    ("unavailable", "2026-11-30T17:59:58+00:00", False),  # back after a reload
    (PREV, PREV, False),                               # nothing new
    (PREV, "unavailable", False),
    (PREV, "unknown", False),
    (PREV, None, False),                               # entity removed
    (PREV, "2026-11-30T17:50:00+00:00", False),        # stale: not a press now
    (PREV, "not a time", False),
    (PREV, "2026-11-30T17:59:58", False),              # naive time
    (PREV, "2026-11-30T18:00:30+00:00", True),         # clock 30 s behind: still a press
    (PREV, "2026-11-30T18:05:00+00:00", False),        # far in the future
])
def test_event_press(eufy, old, new, expected):
    from datetime import datetime
    assert eufy.event_press(_st(old), _st(new), datetime.fromisoformat(NOW)) is expected


def test_role_for_unique_id_unrecognised_suffix_is_none(eufy):
    assert eufy._role_for_unique_id(_uid("someFutureFeature")) is None
    assert eufy._role_for_unique_id("") is None
    assert eufy._role_for_unique_id(None) is None


def test_vehicle_detected_binary_sensor_is_deliberately_not_mapped(eufy):
    # The "clean" binary_sensor exists on real hardware but ships disabled by
    # the integration and unproven — "vehicle" maps to the
    # motionDetectionTypeVehicle switch instead (see eufy.py's comment). This
    # locks in that choice against an accidental re-add of the other mapping.
    assert eufy._role_for_unique_id(_uid("vehicleDetected")) is None


def test_stranger_does_not_also_match_plain_person_role(eufy):
    # A naive .endswith("_device_personDetected") would ALSO match
    # "...stranger_device_personDetected"-shaped strings if suffix order were
    # wrong; confirm the real suffixes are checked distinctly.
    assert eufy._role_for_unique_id(_uid("strangerPersonDetected")) == "stranger"
    assert eufy._role_for_unique_id(_uid("personDetected")) == "person"


# ── is_eufy_camera ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("family", [FRONT_DOOR_BELL_FAMILY, ANKER_DOORBELL_FAMILY])
def test_is_eufy_camera_true_for_eufy_platform(eufy, fake_hass, family):
    _set_registry(eufy, family)
    assert eufy.is_eufy_camera(fake_hass, "camera.front_door_bell") is True


def test_is_eufy_camera_false_for_other_platform(eufy, fake_hass):
    _set_registry(eufy, [_Entry("camera.nest_cam", "nest", "dev2", "nest_uid")])
    assert eufy.is_eufy_camera(fake_hass, "camera.nest_cam") is False


def test_is_eufy_camera_false_for_unknown_entity(eufy, fake_hass):
    _set_registry(eufy, [])
    assert eufy.is_eufy_camera(fake_hass, "camera.does_not_exist") is False


def test_is_eufy_camera_never_raises_on_registry_error(eufy, fake_hass):
    eufy._er_mod.async_get = lambda hass: (_ for _ in ()).throw(RuntimeError("boom"))
    assert eufy.is_eufy_camera(fake_hass, "camera.front_door_bell") is False


# ── discover_roles ───────────────────────────────────────────────────────────

def test_discover_roles_maps_the_full_real_sibling_family(eufy, fake_hass):
    _set_registry(eufy, FRONT_DOOR_BELL_FAMILY)
    roles = eufy.discover_roles(fake_hass, "camera.front_door_bell")
    assert roles == {
        "ringing": "binary_sensor.front_door_bell_ringing",
        "person": "binary_sensor.front_door_bell_person_detected",
        "stranger": "binary_sensor.front_door_bell_stranger_person_detected",
        "identity": "binary_sensor.front_door_bell_identity_person_detected",
        "pet": "binary_sensor.front_door_bell_pet_detected",
        "crying": "binary_sensor.front_door_bell_crying_detected",
        "sound": "binary_sensor.front_door_bell_sound_detected",
        "package_delivered": "binary_sensor.front_door_bell_package_delivered",
        "package_stranded": "binary_sensor.front_door_bell_package_stranded",
        "package_taken": "binary_sensor.front_door_bell_package_taken",
        "snooze": "binary_sensor.front_door_bell_snooze",
        "event_image": "image.front_door_bell_event_image",
    }


def test_discover_roles_ignores_debug_and_camera_entities(eufy, fake_hass):
    _set_registry(eufy, FRONT_DOOR_BELL_FAMILY)
    roles = eufy.discover_roles(fake_hass, "camera.front_door_bell")
    assert "debug" not in roles
    assert all(v != "camera.front_door_bell" for v in roles.values())


def test_discover_roles_only_matches_same_device(eufy, fake_hass):
    other_device = FRONT_DOOR_BELL_FAMILY + [
        _Entry("binary_sensor.backyard_ringing", "eufy_security", "different-device", _uid("ringing")),
    ]
    _set_registry(eufy, other_device)
    roles = eufy.discover_roles(fake_hass, "camera.front_door_bell")
    assert roles["ringing"] == "binary_sensor.front_door_bell_ringing"


def test_discover_roles_empty_for_non_eufy_camera(eufy, fake_hass):
    _set_registry(eufy, [_Entry("camera.nest_cam", "nest", "dev2", "nest_uid")])
    assert eufy.discover_roles(fake_hass, "camera.nest_cam") == {}


def test_discover_roles_empty_for_unregistered_camera(eufy, fake_hass):
    _set_registry(eufy, [])
    assert eufy.discover_roles(fake_hass, "camera.ghost") == {}


def test_discover_roles_never_raises(eufy, fake_hass):
    eufy._er_mod.async_get = lambda hass: (_ for _ in ()).throw(RuntimeError("boom"))
    assert eufy.discover_roles(fake_hass, "camera.front_door_bell") == {}


def test_discover_roles_survives_a_rename(eufy, fake_hass):
    # entity_id changed (user renamed it); unique_id (immutable) unchanged.
    renamed = [
        _Entry("camera.porch_cam", "eufy_security", DEVICE, _uid("camera")),
        _Entry("binary_sensor.porch_cam_ringing", "eufy_security", DEVICE, _uid("ringing")),
    ]
    _set_registry(eufy, renamed)
    roles = eufy.discover_roles(fake_hass, "camera.porch_cam")
    assert roles["ringing"] == "binary_sensor.porch_cam_ringing"


def test_discover_roles_picks_up_vehicle_on_a_driveway_style_camera(eufy, fake_hass):
    # Real-world case: an outdoor camera with no doorbell/package hardware but
    # with vehicle detection — via the motionDetectionTypeVehicle switch, not
    # the vehicleDetected binary_sensor (both can exist on a supported
    # driveway camera, but the binary_sensor ships disabled and is not a
    # reliable event source, while the switch produces event transitions).
    driveway = [
        _Entry("camera.driveway", "eufy_security", DEVICE, _uid("camera")),
        _Entry("binary_sensor.driveway_person_detected", "eufy_security", DEVICE, _uid("personDetected")),
        _Entry("switch.driveway_motion_detection_type_vehicle", "eufy_security", DEVICE, _uid("motionDetectionTypeVehicle")),
    ]
    _set_registry(eufy, driveway)
    roles = eufy.discover_roles(fake_hass, "camera.driveway")
    assert roles["vehicle"] == "switch.driveway_motion_detection_type_vehicle"
    assert "ringing" not in roles
    assert "package_delivered" not in roles


def test_discover_roles_ignores_the_unmapped_vehicle_binary_sensor_even_when_present(eufy, fake_hass):
    # Both the switch AND the disabled binary_sensor exist on the same real
    # device (confirmed live). Only the switch may win "vehicle" — mapping
    # both would make it nondeterministic which entity gets watched.
    driveway = [
        _Entry("camera.driveway", "eufy_security", DEVICE, _uid("camera")),
        _Entry("binary_sensor.driveway_vehicle_detected", "eufy_security", DEVICE, _uid("vehicleDetected")),
        _Entry("switch.driveway_motion_detection_type_vehicle", "eufy_security", DEVICE, _uid("motionDetectionTypeVehicle")),
    ]
    _set_registry(eufy, driveway)
    roles = eufy.discover_roles(fake_hass, "camera.driveway")
    assert roles["vehicle"] == "switch.driveway_motion_detection_type_vehicle"


def test_all_camera_roles_keeps_every_eufy_security_camera(eufy, fake_hass, monkeypatch):
    # The one-camera-per-device rule is only for the anker integration;
    # eufy_security setups behave exactly as before.
    family = FRONT_DOOR_BELL_FAMILY + [
        _Entry("camera.front_door_bell_2", "eufy_security", DEVICE, _uid("camera")),
    ]
    _set_registry(eufy, family)
    monkeypatch.setitem(sys.modules, "jc.camera", types.SimpleNamespace(
        active_cameras=lambda hass: ["camera.front_door_bell", "camera.front_door_bell_2"]))
    assert sorted(eufy.all_camera_roles(fake_hass)) == ["camera.front_door_bell", "camera.front_door_bell_2"]


@pytest.mark.parametrize("event_type, kind", [
    ("person", "person"),
    ("loitering", "person"),
    ("stranger", "stranger"),
    ("identified_person", "known"),
    ("family_member", "known"),
    ("IDENTIFIED_PERSON", "known"),
    ("vehicle", None),
    ("", None),
    (None, None),
])
def test_detection_kind(eufy, event_type, kind):
    assert eufy.detection_kind(event_type) == kind
