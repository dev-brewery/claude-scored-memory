"""Tests for ComplianceMemory CRUD + upsert behavior."""
from claude_scored_memory._vendored.store import ComplianceMemory


def test_store_and_retrieve(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    result = mem.store_violation(
        rule_id="r1", pattern="p1", context="c1", severity=1.5, category="behavior"
    )
    assert result["status"] == "stored"
    assert result["frequency"] == 1

    got = mem.get(result["id"])
    assert got is not None
    assert got["rule_id"] == "r1"
    assert got["frequency"] == 1


def test_upsert_increments_frequency(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    mem.store_violation(rule_id="r1", pattern="p1", context="c1")
    mem.store_violation(rule_id="r1", pattern="p1", context="c2")
    second = mem.store_violation(rule_id="r1", pattern="p1", context="c3")
    assert second["frequency"] == 3


def test_different_patterns_are_different_rows(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    mem.store_violation(rule_id="r1", pattern="p1", context="c")
    mem.store_violation(rule_id="r1", pattern="p2", context="c")
    stats = mem.stats()
    assert stats["active"] == 2


def test_list_filters_by_category(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    mem.store_violation(rule_id="r1", pattern="p", context="c", category="behavior")
    mem.store_violation(rule_id="r2", pattern="p", context="c", category="security")
    beh = mem.list_violations(category="behavior")
    sec = mem.list_violations(category="security")
    assert len(beh) == 1
    assert len(sec) == 1
    assert beh[0]["category"] == "behavior"
    assert sec[0]["category"] == "security"


def test_query_returns_relevant(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    mem.store_violation(
        rule_id="r1",
        pattern="git commit secret token",
        context="committing secrets",
        severity=2.5,
    )
    mem.store_violation(
        rule_id="r2",
        pattern="aquarium water temperature",
        context="fish tank",
        severity=1.0,
    )
    results = mem.query_relevant_violations("commit a secret to git", min_score=0.0)
    assert len(results) >= 1
    # The secret rule should rank above the unrelated aquarium rule.
    assert results[0]["rule_id"] == "r1"


def test_suppress_removes_from_query(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    stored = mem.store_violation(rule_id="r1", pattern="foo bar", context="x", severity=2.0)
    assert len(mem.query_relevant_violations("foo bar", min_score=0.0)) == 1
    mem.suppress(stored["id"], note="fp")
    assert len(mem.query_relevant_violations("foo bar", min_score=0.0)) == 0
