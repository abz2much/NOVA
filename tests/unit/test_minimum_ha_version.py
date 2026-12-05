"""The oldest Home Assistant Nova supports is stated in several places, and
CI's minimum-HA job tests exactly that version (8.88.0). They must agree, or
Nova would claim a version nothing tests."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _stated() -> dict[str, str]:
    found = {"hacs.json": json.loads(_read("hacs.json"))["homeassistant"]}
    for rel, pattern in (
        ("README.md", r"Home Assistant (\d{4}\.\d+\.\d+) or newer"),
        ("docs/getting-started.md", r"Home Assistant (\d{4}\.\d+\.\d+) or newer"),
        ("custom_components/nova/blueprints/nova_doorbell_analyze.yaml",
         r"min_version: (\d{4}\.\d+\.\d+)"),
        ("custom_components/nova/blueprints/nova_face_recognized.yaml",
         r"min_version: (\d{4}\.\d+\.\d+)"),
        (".github/workflows/validate.yml", r'MIN_HA: "(\d{4}\.\d+\.\d+)"'),
    ):
        hits = re.findall(pattern, _read(rel))
        assert len(hits) == 1, f"{rel}: expected one stated minimum, found {hits}"
        found[rel] = hits[0]
    return found


def test_every_stated_minimum_matches_hacs_json():
    stated = _stated()
    assert set(stated.values()) == {stated["hacs.json"]}, stated


def test_the_minimum_is_one_whose_wyoming_fits_nova():
    """Home Assistant before 2026.10 pins wyoming below the 1.10.2 Nova needs."""
    year, month, _ = (int(x) for x in json.loads(_read("hacs.json"))["homeassistant"].split("."))
    assert (year, month) >= (2026, 10)
