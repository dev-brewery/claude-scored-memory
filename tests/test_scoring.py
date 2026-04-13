"""Tests for the vendored scoring formula.

Validates min(freq,10)/10 * 2^(-days/7) * severity against known cases.
"""
from datetime import timedelta

from claude_scored_memory._vendored._primitives import _iso, _now_utc
from claude_scored_memory._vendored.models import ComplianceViolation
from claude_scored_memory._vendored.store import ComplianceMemory


def _violation(frequency: int, severity: float, days_ago: float) -> ComplianceViolation:
    now = _now_utc()
    last_seen = _iso(now - timedelta(days=days_ago))
    return ComplianceViolation(
        id="test-id",
        rule_id="test.rule",
        pattern="p",
        context="c",
        category="behavior",
        severity=severity,
        frequency=frequency,
        first_seen_at=last_seen,
        last_seen_at=last_seen,
        embedding_id=None,
        archived_at=None,
        suppressed=False,
        suppress_note=None,
    )


def test_freq10_day0_sev1_is_one(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    v = _violation(frequency=10, severity=1.0, days_ago=0.0)
    score = mem.calculate_violation_score(v)
    assert abs(score - 1.0) < 0.01


def test_freq10_day7_sev1_is_half(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    v = _violation(frequency=10, severity=1.0, days_ago=7.0)
    score = mem.calculate_violation_score(v)
    assert abs(score - 0.5) < 0.01


def test_freq_cap_at_10(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    v10 = _violation(frequency=10, severity=1.0, days_ago=0.0)
    v100 = _violation(frequency=100, severity=1.0, days_ago=0.0)
    assert abs(mem.calculate_violation_score(v10) - mem.calculate_violation_score(v100)) < 0.0001


def test_severity_multiplies(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    v1 = _violation(frequency=10, severity=1.0, days_ago=0.0)
    v2 = _violation(frequency=10, severity=2.5, days_ago=0.0)
    assert abs(mem.calculate_violation_score(v2) - 2.5 * mem.calculate_violation_score(v1)) < 0.01


def test_old_violations_decay_toward_zero(tmp_path):
    mem = ComplianceMemory(tmp_path / "m")
    v = _violation(frequency=10, severity=1.0, days_ago=60.0)
    # 2^(-60/7) ≈ 0.0026
    score = mem.calculate_violation_score(v)
    assert 0.0 < score < 0.01
