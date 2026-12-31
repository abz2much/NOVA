"""The script that tells CI which packages Home Assistant's components need."""
import importlib.util
import json
import pathlib
import sys
import types

SCRIPT = pathlib.Path(__file__).parents[2] / "scripts" / "ha_component_requirements.py"


def test_what_a_component_depends_on_is_installed_too(tmp_path, monkeypatch):
    """Home Assistant installs it, and 2027.1's zwave_js can't load without usb's."""
    components = tmp_path / "components"
    for name, manifest in {
            "radio": {"requirements": ["radio-lib==1"], "dependencies": ["usb", "http"]},
            "usb": {"requirements": ["usb-lib==2"], "dependencies": ["http"]},
            "http": {"dependencies": ["radio"]}}.items():      # a loop must still end
        (components / name).mkdir(parents=True)
        (components / name / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "package_constraints.txt").write_text("habluetooth==3\nother==4\n")
    fake = types.ModuleType("homeassistant.components")
    fake.__file__ = str(components / "__init__.py")
    package = types.ModuleType("homeassistant")
    package.components = fake
    monkeypatch.setitem(sys.modules, "homeassistant", package)
    monkeypatch.setitem(sys.modules, "homeassistant.components", fake)
    spec = importlib.util.spec_from_file_location("ha_component_requirements", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    assert script.requirements(["radio"]) == ["radio-lib==1", "usb-lib==2", "habluetooth==3"]
