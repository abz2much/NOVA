"""The fix runner: only the allow-listed flow class, only its listed options,
and the flow is always closed. The real check-before-first-step against Home
Assistant's flow manager is in tests/integration/test_repairs_flow.py."""
import types

import pytest


@pytest.fixture
def fl(load):
    return load("repairs.flows")


@pytest.fixture
def entry(load):
    return load("repairs.kinds").AllowEntry("tests.fake", "MenuFlow", ("remove", "ignore"))


ISSUE = types.SimpleNamespace(domain="fake", issue_id="i1")


class FakeManager:
    def __init__(self, *, init=None, menu=("remove", "manage", "ignore"),
                 finish="create_entry", fail_configure=False):
        self.init_error, self.menu, self.finish = init, menu, finish
        self.fail_configure = fail_configure
        self.configured, self.aborted = [], []

    async def async_init(self, handler, *, context=None, data=None):
        assert context == {"issue_id": "i1"} and data == {"issue_id": "i1"}
        if self.init_error:
            raise self.init_error
        return {"type": "menu", "flow_id": "f1", "menu_options": list(self.menu)}

    async def async_configure(self, flow_id, user_input):
        if self.fail_configure:
            raise RuntimeError("boom")
        self.configured.append(user_input)
        return {"type": self.finish, "flow_id": flow_id}

    def async_abort(self, flow_id):
        self.aborted.append(flow_id)


async def test_changed_flow_class_is_refused_before_init(fl, entry):
    m = FakeManager(init=fl.NotAllowListed("other class"))
    assert await fl.run(None, ISSUE, entry, "remove", manager=m) == "refused"
    assert m.configured == []


def test_flow_matches_exact_class_only(fl, entry):
    MenuFlow = type("MenuFlow", (), {"__module__": "tests.fake"})
    Sub = type("MenuFlow", (MenuFlow,), {"__module__": "tests.other"})
    assert fl.flow_matches(MenuFlow(), entry) is True
    assert fl.flow_matches(Sub(), entry) is False


@pytest.mark.parametrize("option", ["manage", "restart", "remove_all"])
async def test_option_not_on_entry_is_not_run(fl, entry, option):
    m = FakeManager()
    assert await fl.run(None, ISSUE, entry, option, manager=m) == "not_offered"
    assert m.configured == [] and m.aborted == ["f1"]


@pytest.mark.parametrize("kwargs,expected", [
    ({}, "fixed"),
    ({"finish": "abort"}, "aborted"),
    ({"fail_configure": True}, "failed"),
])
async def test_flow_is_always_aborted(fl, entry, kwargs, expected):
    m = FakeManager(**kwargs)
    assert await fl.run(None, ISSUE, entry, "remove", manager=m) == expected
    assert m.aborted == ["f1"]


async def test_options_lists_only_entry_options(fl, entry):
    m = FakeManager()
    assert await fl.options(None, ISSUE, entry, manager=m) == ["remove", "ignore"]
    assert m.aborted == ["f1"]
