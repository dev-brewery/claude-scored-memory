"""End-to-end roundtrip: run the bridge subprocess, verify it reads/writes
the SQLite store and rules file correctly."""
import json
import subprocess
import sys
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def _bridge(command: str, payload: dict, root: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "claude_scored_memory._vendored.bridge", command, "--root", str(root)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert proc.returncode == 0, f"bridge failed: stderr={proc.stderr}"
    return json.loads(proc.stdout)


def test_bridge_stats_on_empty_store(tmp_path):
    result = _bridge("stats", {}, tmp_path / "m")
    assert result["status"] == "ok"
    assert result["active"] == 0


def test_bridge_store_then_query(tmp_path):
    root = tmp_path / "m"
    stored = _bridge(
        "store_violation",
        {
            "rule_id": "r1",
            "pattern": "commit secret token",
            "context": "unit test",
            "severity": 2.5,
            "category": "security",
        },
        root,
    )
    assert stored["status"] == "stored"

    queried = _bridge(
        "query",
        {"current_context": "about to commit a secret", "min_score": 0.0, "top_k": 5},
        root,
    )
    assert queried["status"] == "ok"
    assert queried["count"] >= 1


def test_bridge_check_with_rules(tmp_path):
    rules_path = FIXTURES / "rules_minimal.yaml"
    result = _bridge(
        "check",
        {
            "text": "I hear you, going forward that should work.",
            "context": "unit test",
            "rules_path": str(rules_path),
        },
        tmp_path / "m",
    )
    assert result["status"] == "ok"
    assert result["stored"] >= 2  # pandering + unverified_claim (at least)
    rule_ids = {m["rule_id"] for m in result["matches"]}
    assert "behavior.no_pandering" in rule_ids
    assert "behavior.unverified_claim" in rule_ids


def test_bridge_build_prompt_context_empty_store(tmp_path):
    result = _bridge(
        "build_prompt_context",
        {"current_context": "anything", "top_k": 5, "min_score": 0.05},
        tmp_path / "m",
    )
    assert result["status"] == "ok"
    assert result["context"] == ""


def test_bridge_build_prompt_context_after_check(tmp_path):
    root = tmp_path / "m"
    rules_path = FIXTURES / "rules_minimal.yaml"
    # Seed a violation via check
    _bridge(
        "check",
        {
            "text": "I hear you, that should work.",
            "context": "seed",
            "rules_path": str(rules_path),
        },
        root,
    )
    # Now ask for the prompt context
    result = _bridge(
        "build_prompt_context",
        {"current_context": "I hear you", "top_k": 5, "min_score": 0.0},
        root,
    )
    assert result["status"] == "ok"
    assert "<compliance-violations>" in result["context"]
    assert "behavior.no_pandering" in result["context"]
