"""Nova's short fixed jobs (camera reasoning, vision, briefings, the
classifier, the package check and suggestion review) run with the model's
thinking off, so hidden thinking cannot use up their small output limits.
The conversation agent and every other job keep the model's default, and a
caller can keep thinking for one call (the intrusion vision check)."""
from __future__ import annotations

import pytest

from fakes import FakeHass

SHORT = ["camera_reasoning", "vision", "briefing", "classifier", "package",
         "suggestion_review"]
DEFAULT = ["llm", "reasoning", "sentinel", "summary", "scenes", "coverage"]


@pytest.fixture
def sent(load, monkeypatch):
    """execute_chat on a real adapter subclass that records each request."""
    activity = load("providers.activity")
    pa = load("provider_activity")
    monkeypatch.setattr(pa, "db_path_for", lambda hass: "in-memory")
    monkeypatch.setattr(pa, "record", lambda *a, **k: None)
    base, models = load("providers.base"), load("providers.models")
    requests = []

    class Adapter(base.LLMProvider):
        name = "fake"

        def complete(self, request):
            requests.append(request)
            return models.ChatResponse(text="ok")

    async def call(role, **kw):
        await activity.execute_chat(FakeHass(), Adapter("", "m"),
                                    [{"role": "user", "content": "q"}],
                                    role=role, data_category="text", **kw)
        return requests[-1]
    return call


@pytest.mark.parametrize("role", SHORT)
async def test_a_short_job_runs_without_thinking(sent, role):
    assert (await sent(role)).thinking is False


@pytest.mark.parametrize("role", DEFAULT)
async def test_other_jobs_keep_the_models_default(sent, role):
    assert (await sent(role)).thinking is True


async def test_a_caller_can_keep_thinking_for_one_short_call(sent):
    assert (await sent("vision", thinking=True)).thinking is True
