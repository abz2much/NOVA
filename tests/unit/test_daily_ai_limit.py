"""Daily AI limit: a cap on the tokens Nova sends to cloud AI providers in
one day. Off (0) by default. Over the limit, cloud calls are refused until
local midnight, the phones set up for Nova's alerts get one message that
day, and a refusal never counts as the provider failing. Local models and
the safety roles (camera analysis, camera reasoning, sentinel alerts and
connection tests) are never counted or refused."""
import pytest

from fakes import FakeHass

DAY = "2026-12-11"


@pytest.fixture
def pa(load):
    return load("provider_activity")


@pytest.fixture
def lim(load):
    return load("daily_ai_limit")


@pytest.fixture(autouse=True)
def _fresh_state(lim, monkeypatch):
    monkeypatch.setattr(lim, "_STATE", {"told": None, "refused": None})


@pytest.fixture
def activity(load):
    return load("providers.activity")


# ── Counting ───────────────────────────────────────────────────────────

def test_only_cloud_tokens_of_counted_roles_are_added_up(pa, lim, tmp_path):
    db = str(tmp_path / "a.db")
    pa.record("groq", "m", "llm", "cloud", "text", True, 100, 20, day=DAY, db_path=db)
    pa.record("groq", "m", "briefing", "cloud", "text", False, 30, None, day=DAY, db_path=db)
    pa.record("custom", "m", "llm", "unknown", "text", True, 5, 5, day=DAY, db_path=db)
    pa.record("ollama", "m", "llm", "local", "text", True, 999, 999, day=DAY, db_path=db)
    for role in ("vision", "camera_reasoning", "sentinel", "connection_test"):
        pa.record("openai", "m", role, "cloud", "text", True, 1000, 1000, day=DAY, db_path=db)
    pa.record("groq", "m", "llm", "cloud", "text", True, 7000, 0, day="2026-12-10", db_path=db)
    assert pa.cloud_tokens_on(DAY, lim.EXEMPT_ROLES, db_path=db) == 160


def test_an_empty_or_missing_store_counts_nothing(pa, lim, tmp_path):
    assert pa.cloud_tokens_on(DAY, lim.EXEMPT_ROLES, db_path=str(tmp_path / "none.db")) == 0


def test_the_exempt_roles_are_the_approved_ones(lim):
    assert lim.EXEMPT_ROLES == frozenset({"vision", "camera_reasoning", "sentinel", "connection_test"})


# ── The gate in execute_chat ───────────────────────────────────────────

class _Cloud:
    name, model, base_url = "openai", "gpt-4o", None

    def __init__(self):
        self.calls = 0

    def chat(self, messages, **kw):
        self.calls += 1
        return {"text": "ok", "usage": {"input_tokens": 1, "output_tokens": 1}}


class _Local(_Cloud):
    name, model = "ollama", "llama3"


@pytest.fixture
def gate(load, lim, pa, monkeypatch):
    """execute_chat with a limit and today's spend under the test's control.
    Samples and phone messages are collected, not written or sent."""
    state = {"limit": 1000, "used": 0, "samples": [], "sent": []}
    monkeypatch.setattr(lim, "limit", lambda hass: state["limit"])
    monkeypatch.setattr(pa, "db_path_for", lambda hass: "in-memory")
    monkeypatch.setattr(pa, "cloud_tokens_on", lambda day, exempt, db_path=None: state["used"])
    monkeypatch.setattr(pa, "record", lambda *a, **k: state["samples"].append(a))
    monkeypatch.setattr(lim, "_today", lambda: state.get("day", DAY))

    async def deliver(hass, req):
        state["sent"].append(req)
    monkeypatch.setattr(lim, "_deliver", deliver)
    return state


async def _call(activity, provider, role="llm", hass=None):
    return await activity.execute_chat(hass or FakeHass(), provider,
                                       [{"role": "user", "content": "hi"}],
                                       role=role, data_category="text")


async def test_under_the_limit_a_cloud_call_runs(activity, gate):
    gate["used"] = 999
    provider = _Cloud()
    assert (await _call(activity, provider)).text == "ok"
    assert provider.calls == 1 and gate["sent"] == []


async def test_at_the_limit_a_cloud_call_is_refused_and_not_recorded(activity, lim, gate):
    gate["used"] = 1000
    provider = _Cloud()
    with pytest.raises(lim.DailyLimitReached) as err:
        await _call(activity, provider)
    assert provider.calls == 0 and gate["samples"] == []
    assert err.value.kind.value == "daily_limit" and not err.value.retryable


async def test_a_limit_of_zero_is_off(activity, gate):
    gate.update(limit=0, used=10**9)
    provider = _Cloud()
    await _call(activity, provider)
    assert provider.calls == 1


async def test_a_local_model_is_never_refused(activity, gate):
    gate["used"] = 10**9
    provider = _Local()
    await _call(activity, provider)
    assert provider.calls == 1


@pytest.mark.parametrize("role", ["vision", "camera_reasoning", "sentinel", "connection_test"])
async def test_safety_roles_are_never_refused(activity, gate, role):
    gate["used"] = 10**9
    provider = _Cloud()
    await _call(activity, provider, role=role)
    assert provider.calls == 1


async def test_the_phones_hear_once_a_day(activity, lim, gate):
    gate["used"] = 5000
    hass = FakeHass()
    for _ in range(3):
        with pytest.raises(lim.DailyLimitReached):
            await _call(activity, _Cloud(), hass=hass)
    (req,) = gate["sent"]
    assert req.phone_only is True
    assert "1,000" in req.message and "midnight" in req.message
    gate["day"] = "2026-12-12"
    with pytest.raises(lim.DailyLimitReached):
        await _call(activity, _Cloud(), hass=hass)
    assert len(gate["sent"]) == 2


async def test_a_refusal_is_remembered_for_the_turn(activity, lim, gate):
    hass = FakeHass()
    start = lim.mark(hass)
    assert lim.refused_since(hass, start) is False
    gate["used"] = 5000
    with pytest.raises(lim.DailyLimitReached):
        await _call(activity, _Cloud(), hass=hass)
    assert lim.refused_since(hass, start) is True
    assert lim.refused_since(hass, lim.mark(hass)) is False


def test_a_bad_setting_reads_as_off(lim, monkeypatch, load):
    world = load("world")
    for raw, want in (("abc", 0), (-5, 0), ("2500", 2500), (None, 0), (True, 0)):
        monkeypatch.setattr(world, "setting", lambda hass, key, default, raw=raw: raw)
        assert lim.limit(FakeHass()) == want


# ── The breaker ────────────────────────────────────────────────────────

async def test_the_reasoning_breaker_ignores_a_refusal(load, lim, monkeypatch):
    co = load("cognitive.coordinator")
    conn = load("connectivity")
    failures = []
    monkeypatch.setattr(conn, "record_failure", lambda tier="agent": failures.append(tier))
    co.record_failure_for(lim.DailyLimitReached("groq"), "reasoning")
    co.record_failure_for(RuntimeError("down"), "reasoning")
    assert failures == ["reasoning"]


async def test_chat_does_not_count_a_refused_turn_against_the_breaker(load, lim, gate, monkeypatch):
    conn = load("connectivity")
    failures = []
    monkeypatch.setattr(conn, "record_failure", lambda tier="agent": failures.append(tier))
    hass = FakeHass()
    start = lim.mark(hass)
    assert lim.count_agent_failure(hass, start) is True      # a real failure
    gate["used"] = 5000
    with pytest.raises(lim.DailyLimitReached):
        await _call(load("providers.activity"), _Cloud(), hass=hass)
    assert lim.count_agent_failure(hass, start) is False     # the limit, not the provider
    assert failures == ["agent"]


def test_the_offline_reply_says_why(lim):
    text = lim.limit_reply(", sir")
    assert "daily AI limit" in text and "midnight" in text and ", sir" in text


def test_both_chat_failure_paths_use_the_limit_helpers():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "custom_components" / "nova"
           / "conversation.py").read_text(encoding="utf-8")
    assert src.count("_limit.count_agent_failure(self.hass, limit_start)") == 2
    assert src.count("_limit.limit_reply(addr)") == 2
    assert src.count("connectivity.record_failure()") == 0


# ── Setting ────────────────────────────────────────────────────────────

def test_the_setting_is_declared_off_by_default(load):
    schema = load("settings_schema")
    (s,) = [s for s in schema._ALL if s.key == "ai_daily_token_limit"]
    assert s.kind == "number" and s.default == 0
