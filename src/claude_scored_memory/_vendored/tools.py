# Vendored from Scored-Memory (scored_memory/tools.py).
from __future__ import annotations

from pathlib import Path
from typing import Any

from .rules import load_rules, match_rules
from .store import ComplianceMemory, build_prompt_context


def compliance_store_violation(
    rule_id: str,
    pattern: str,
    context: str,
    severity: float = 1.0,
    category: str = "behavior",
    root: str | Path = "memory",
) -> dict[str, Any]:
    mem = ComplianceMemory(root)
    return mem.store_violation(
        rule_id=rule_id,
        pattern=pattern,
        context=context,
        severity=severity,
        category=category,
    )


def compliance_query(
    current_context: str,
    top_k: int = 5,
    min_score: float = 0.3,
    root: str | Path = "memory",
) -> dict[str, Any]:
    mem = ComplianceMemory(root)
    results = mem.query_relevant_violations(
        context=current_context, top_k=top_k, min_score=min_score
    )
    return {"status": "ok", "results": results, "count": len(results)}


def compliance_get(
    violation_id: str,
    root: str | Path = "memory",
) -> dict[str, Any] | None:
    mem = ComplianceMemory(root)
    return mem.get(violation_id)


def compliance_list(
    category: str | None = None,
    limit: int = 50,
    root: str | Path = "memory",
) -> dict[str, Any]:
    mem = ComplianceMemory(root)
    items = mem.list_violations(category=category, limit=limit)
    return {"status": "ok", "items": items, "count": len(items)}


def compliance_stats(root: str | Path = "memory") -> dict[str, Any]:
    mem = ComplianceMemory(root)
    stats = mem.stats()
    stats["status"] = "ok"
    return stats


def compliance_check_and_store(
    text: str,
    context: str,
    rules_path: str | Path = "rules/compliance-rules.yaml",
    root: str | Path = "memory",
) -> dict[str, Any]:
    """Load rules, match against text, store any hits."""
    rules = load_rules(rules_path)
    matches = match_rules(text, rules)
    if not matches:
        return {"status": "ok", "matches": [], "stored": 0}

    mem = ComplianceMemory(root)
    stored = []
    for rule, matched_pattern in matches:
        result = mem.store_violation(
            rule_id=rule.id,
            pattern=matched_pattern,
            context=context,
            severity=rule.severity,
            category=rule.category,
        )
        stored.append(result)

    return {
        "status": "ok",
        "matches": [{"rule_id": r.id, "pattern": p} for r, p in matches],
        "stored": len(stored),
    }


def compliance_build_prompt_context(
    current_context: str,
    top_k: int = 5,
    min_score: float = 0.3,
    root: str | Path = "memory",
) -> str:
    """Query violations and return formatted XML block for prompt injection."""
    mem = ComplianceMemory(root)
    results = mem.query_relevant_violations(
        context=current_context, top_k=top_k, min_score=min_score
    )
    return build_prompt_context(results, max_items=top_k)
