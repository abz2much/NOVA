"""Security watch: the check runner. A check that cannot run is reported as
not checked, never as fine."""
import pytest


@pytest.fixture
def m(load):
    return load("security.models")


@pytest.fixture
def ck(load):
    return load("security.checks")


def _ctx(m):
    return m.Ctx(settings={}, now=1000.0, away=False, night=False, known={})


def _cat(m, *checks):
    return tuple(checks)


def _fires(sev, key="x"):
    def fn(facts, ctx):
        return [_F(sev, key)]
    return fn


_F = None


@pytest.fixture(autouse=True)
def _finding_factory(m):
    global _F
    _F = lambda sev, key: m.Finding(check="c_" + sev, key=key, severity=sev, title=sev)


def test_missing_fact_is_not_checked(m, ck):
    cat = (m.Check("needs_a", "ha", frozenset({"a"}), _fires("high")),
           m.Check("needs_b", "ha", frozenset({"b"}), _fires("low")))
    found, skipped = ck.run_checks({"a": [], "b": None}, _ctx(m), {"ha"}, catalogue=cat)
    assert [f.severity for f in found] == ["high"]
    assert skipped == [("needs_b", "needs b")]


def test_family_off_is_skipped(m, ck):
    cat = (m.Check("radio_one", "radio", frozenset(), _fires("high")),)
    found, skipped = ck.run_checks({}, _ctx(m), {"ha"}, catalogue=cat)
    assert found == [] and skipped == []


def test_raising_check_is_not_checked(m, ck):
    def boom(facts, ctx):
        raise RuntimeError("bad data")
    cat = (m.Check("boom", "ha", frozenset(), boom),)
    found, skipped = ck.run_checks({}, _ctx(m), {"ha"}, catalogue=cat)
    assert found == [] and skipped == [("boom", "error")]


def test_findings_sorted_worst_first(m, ck):
    cat = (m.Check("a", "ha", frozenset(), _fires("low", "1")),
           m.Check("b", "ha", frozenset(), _fires("high", "2")),
           m.Check("c", "ha", frozenset(), _fires("medium", "3")))
    found, _ = ck.run_checks({}, _ctx(m), {"ha"}, catalogue=cat)
    assert [f.severity for f in found] == ["high", "medium", "low"]


def test_finding_id(m):
    f = m.Finding(check="addon_unprotected", key="ssh", severity="high", title="t")
    assert f.fid == "addon_unprotected:ssh"


def test_every_check_has_a_name_free_title(load):
    ck = load("security.checks")
    assert {c.id for c in ck.CHECKS} == set(ck.GENERIC_TITLES)
