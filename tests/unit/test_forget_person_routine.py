"""nova/forget_person_routine: the Memory tab removes one learned routine and
gets the list back."""
import pytest

from ws_kit import _Conn, _stub_ws_api


@pytest.fixture
def ws(load, monkeypatch, tmp_path):
    _stub_ws_api(monkeypatch)
    pp = load("person_patterns")
    db = str(tmp_path / "p.db")
    monkeypatch.setattr(pp, "_db_path", lambda: db)
    monkeypatch.setattr(load("automation.patterns").get_analyzer(), "_db", db)
    return load("ws_automation"), pp


async def test_forgetting_a_routine_removes_it_and_sends_the_list(ws, fake_hass):
    handlers, pp = ws
    pp.store("abi", "time_routine", "camera light on at nine")
    pp.store("abi", "time_routine", "porch light on at six")
    gone, kept = (r["id"] for r in sorted(pp.read(), key=lambda r: r["id"]))
    conn = _Conn()
    await handlers.ws_forget_person_routine(
        fake_hass, conn, {"id": 7, "type": "nova/forget_person_routine", "routine_id": gone})
    assert not conn.errors
    (_, result), = conn.results
    assert result["removed"] is True
    assert [r["id"] for r in result["routines"]["abi"]] == [kept]
