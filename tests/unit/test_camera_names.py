"""Renaming a camera inside Nova only (v6.48.0).

display_name decides what a camera is called (Nova's own name, then the Home
Assistant friendly name, then the entity id) and merge_camera_name builds the
saved map, where a blank name means "go back to the Home Assistant name".
The panel and ws_rename_camera both rely on these two.
"""
import sys
import types

import pytest

EID = "camera.x"
HA = "HA Name"


@pytest.fixture
def cam(load, monkeypatch):
    # aiohttp is imported at the top of camera.py and may be missing here
    if "aiohttp" not in sys.modules:
        monkeypatch.setitem(sys.modules, "aiohttp", types.ModuleType("aiohttp"))
    return load("camera")


# ── display_name ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("friendly, names, shown", [
    (HA, {EID: "Bedroom 2"}, "Bedroom 2"),       # Nova's name wins
    (HA, {EID: "  Porch  "}, "Porch"),           # and is trimmed
    (HA, {EID: "   "}, HA),                       # blank falls back
    (HA, {}, HA),
    (HA, None, HA),
    (HA, {EID: 42}, HA),                          # non-text entry ignored
    (HA, {EID: None}, HA),
    (HA, {"camera.other": "Garage"}, HA),         # another camera's entry
    (None, {}, EID),                              # last resort: the id
    ("", {}, EID),
    (None, {EID: "Shed"}, "Shed"),
])
def test_display_name_table(cam, friendly, names, shown):
    assert cam.display_name(EID, friendly, names) == shown


# ── merge_camera_name ───────────────────────────────────────────────────────

def test_new_name_is_added_trimmed(cam):
    assert cam.merge_camera_name({}, EID, "  Front Porch ") == {EID: "Front Porch"}


def test_starting_from_no_map(cam):
    assert cam.merge_camera_name(None, EID, "Hall") == {EID: "Hall"}
    assert cam.merge_camera_name(None, EID, None) == {}


@pytest.mark.parametrize("blank", ["", "   ", None, 7])
def test_blank_name_reverts_only_that_camera(cam, blank):
    before = {EID: "Front Porch", "camera.y": "Garage"}
    assert cam.merge_camera_name(before, EID, blank) == {"camera.y": "Garage"}
    assert before == {EID: "Front Porch", "camera.y": "Garage"}


def test_rename_replaces_and_leaves_the_caller_map_alone(cam):
    before = {EID: "Old"}
    after = cam.merge_camera_name(before, EID, "New")
    assert after == {EID: "New"}
    assert before == {EID: "Old"}
    assert after is not before


def test_reverting_a_camera_with_no_entry_changes_nothing(cam):
    assert cam.merge_camera_name({"camera.y": "G"}, EID, "") == {"camera.y": "G"}


def test_merged_map_reads_back_through_display_name(cam):
    names = cam.merge_camera_name({}, EID, " Workshop ")
    assert cam.display_name(EID, HA, names) == "Workshop"
    names = cam.merge_camera_name(names, EID, "")
    assert cam.display_name(EID, HA, names) == HA


# ── camera_place: what Nova calls the place a camera watches ───────────────

def _registries(monkeypatch, *, entity_area=None, device_area=None,
                areas=None, broken=False):
    entry = types.SimpleNamespace(area_id=entity_area, device_id="dev1")
    device = types.SimpleNamespace(area_id=device_area)
    names = areas if areas is not None else {"front": "Front door"}

    def boom(hass):
        raise RuntimeError("registry not ready")

    er = sys.modules["homeassistant.helpers.entity_registry"]
    dr = sys.modules["homeassistant.helpers.device_registry"]
    ar = sys.modules["homeassistant.helpers.area_registry"]
    monkeypatch.setattr(er, "async_get", boom if broken else lambda hass: (
        types.SimpleNamespace(async_get=lambda eid: entry if eid == EID else None)))
    monkeypatch.setattr(dr, "async_get", lambda hass: types.SimpleNamespace(
        async_get=lambda dev: device if dev == "dev1" else None))
    monkeypatch.setattr(ar, "async_get", lambda hass: types.SimpleNamespace(
        async_get_area=lambda a: (types.SimpleNamespace(name=names[a])
                                  if a in names else None)))


def _hass_with_friendly_name():
    state = types.SimpleNamespace(attributes={"friendly_name": HA})
    return types.SimpleNamespace(states=types.SimpleNamespace(
        get=lambda eid: state if eid == EID else None))


@pytest.mark.parametrize("entity_area, device_area, place", [
    ("front", None, "Front door"),        # the camera's own area
    (None, "front", "Front door"),        # else its device's area
    ("front", "garden", "Front door"),    # its own area wins
    (None, None, HA),                     # no area: the camera's name
    ("gone", None, HA),                   # area id with no area behind it
])
def test_camera_place(cam, monkeypatch, entity_area, device_area, place):
    _registries(monkeypatch, entity_area=entity_area, device_area=device_area,
                areas={"front": "Front door", "garden": "Garden"})
    assert cam.camera_place(_hass_with_friendly_name(), EID) == place


def test_camera_place_falls_back_when_the_registry_fails(cam, monkeypatch):
    _registries(monkeypatch, broken=True)
    assert cam.camera_place(_hass_with_friendly_name(), EID) == HA
