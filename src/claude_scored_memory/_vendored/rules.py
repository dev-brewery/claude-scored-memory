# Vendored from Scored-Memory (scored_memory/rules.py).
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .models import ComplianceRule


def load_rules(rules_path: str | Path) -> list[ComplianceRule]:
    """Parse a YAML rules file into ComplianceRule objects.

    Returns an empty list for an empty file (framework-only install with
    no rules authored yet). Raises ValueError if the file has a top-level
    structure but no `rules` key.
    """
    path = Path(rules_path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return []
    if not isinstance(data, dict) or "rules" not in data:
        raise ValueError(f"Invalid rules file: expected top-level 'rules' key in {path}")
    rules_list = data.get("rules") or []
    return [ComplianceRule.from_dict(r) for r in rules_list]


def match_rules(
    text: str,
    rules: list[ComplianceRule],
) -> list[tuple[ComplianceRule, str]]:
    """Regex-match text against all rule detection_patterns.

    Returns list of (matched_rule, matched_pattern_string) tuples.
    """
    matches: list[tuple[ComplianceRule, str]] = []
    lower = text.lower()

    for rule in rules:
        for pattern in rule.detection_patterns:
            if re.search(pattern, lower, re.IGNORECASE):
                matches.append((rule, pattern))
                break  # One match per rule is enough

    return matches
