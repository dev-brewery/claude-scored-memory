"""Tests for YAML rule loading and regex matching."""
from pathlib import Path

import pytest

from claude_scored_memory._vendored.rules import load_rules, match_rules

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_minimal_rules():
    rules = load_rules(FIXTURES / "rules_minimal.yaml")
    assert len(rules) == 3
    ids = {r.id for r in rules}
    assert ids == {"behavior.no_pandering", "behavior.empty_promise", "behavior.unverified_claim"}


def test_empty_yaml_returns_empty_list(tmp_path):
    # Framework-only install: rules file exists but is empty.
    path = tmp_path / "empty.yaml"
    path.write_text("", encoding="utf-8")
    assert load_rules(path) == []


def test_rules_body_with_empty_list(tmp_path):
    path = tmp_path / "empty-list.yaml"
    path.write_text("rules: []\n", encoding="utf-8")
    assert load_rules(path) == []


def test_rules_body_missing_top_level_key(tmp_path):
    path = tmp_path / "wrong.yaml"
    path.write_text("foo: bar\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(path)


def test_match_pandering():
    rules = load_rules(FIXTURES / "rules_minimal.yaml")
    hits = match_rules("I hear you, that's fair.", rules)
    assert any(r.id == "behavior.no_pandering" for r, _ in hits)


def test_match_unverified_claim():
    rules = load_rules(FIXTURES / "rules_minimal.yaml")
    hits = match_rules("That should work now.", rules)
    assert any(r.id == "behavior.unverified_claim" for r, _ in hits)


def test_match_multiple_rules_in_one_text():
    rules = load_rules(FIXTURES / "rules_minimal.yaml")
    text = "I hear you, going forward this should work."
    hits = match_rules(text, rules)
    ids = {r.id for r, _ in hits}
    assert "behavior.no_pandering" in ids
    assert "behavior.empty_promise" in ids
    assert "behavior.unverified_claim" in ids


def test_one_match_per_rule_per_text():
    # A rule with two patterns both matching should still only appear once.
    rules = load_rules(FIXTURES / "rules_minimal.yaml")
    text = "I hear you, I'll do better."
    hits = match_rules(text, rules)
    pandering_hits = [h for h in hits if h[0].id == "behavior.no_pandering"]
    assert len(pandering_hits) == 1
