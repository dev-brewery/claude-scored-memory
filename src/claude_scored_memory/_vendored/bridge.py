# Vendored from Scored-Memory (scored_memory/bridge.py).
#
# JSON-over-stdin CLI. Called as:
#   python -m claude_scored_memory._vendored.bridge <command> --root <dir>
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .tools import (
    compliance_build_prompt_context,
    compliance_check_and_store,
    compliance_get,
    compliance_list,
    compliance_query,
    compliance_stats,
    compliance_store_violation,
)


def _read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("Input JSON must be an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(prog="claude_scored_memory.bridge")
    parser.add_argument(
        "command",
        choices=[
            "store_violation",
            "query",
            "get",
            "list",
            "stats",
            "check",
            "build_prompt_context",
        ],
    )
    parser.add_argument("--root", default="memory")
    args = parser.parse_args()

    root = Path(args.root)
    payload = _read_stdin_json()

    if args.command == "store_violation":
        result = compliance_store_violation(
            rule_id=str(payload.get("rule_id", "")).strip(),
            pattern=str(payload.get("pattern", "")).strip(),
            context=str(payload.get("context", "")).strip(),
            severity=float(payload.get("severity", 1.0) or 1.0),
            category=str(payload.get("category", "behavior")).strip(),
            root=root,
        )
        print(json.dumps(result))
        return 0

    if args.command == "query":
        raw_score = payload.get("min_score")
        min_score = float(raw_score) if raw_score is not None else 0.05
        result = compliance_query(
            current_context=str(payload.get("current_context", "")).strip(),
            top_k=int(payload.get("top_k", 5) or 5),
            min_score=min_score,
            root=root,
        )
        print(json.dumps(result))
        return 0

    if args.command == "get":
        vid = str(payload.get("id", "")).strip()
        result = compliance_get(violation_id=vid, root=root)
        if result is None:
            print(json.dumps({"not_found": True, "id": vid}))
        else:
            print(json.dumps(result))
        return 0

    if args.command == "list":
        result = compliance_list(
            category=str(payload.get("category", "")).strip() or None,
            limit=int(payload.get("limit", 50) or 50),
            root=root,
        )
        print(json.dumps(result))
        return 0

    if args.command == "stats":
        result = compliance_stats(root=root)
        print(json.dumps(result))
        return 0

    if args.command == "check":
        result = compliance_check_and_store(
            text=str(payload.get("text", "")).strip(),
            context=str(payload.get("context", "")).strip(),
            rules_path=str(payload.get("rules_path", "rules/compliance-rules.yaml")).strip(),
            root=root,
        )
        print(json.dumps(result))
        return 0

    if args.command == "build_prompt_context":
        raw_score = payload.get("min_score")
        min_score = float(raw_score) if raw_score is not None else 0.05
        context_text = compliance_build_prompt_context(
            current_context=str(payload.get("current_context", "")).strip(),
            top_k=int(payload.get("top_k", 5) or 5),
            min_score=min_score,
            root=root,
        )
        print(json.dumps({"status": "ok", "context": context_text}))
        return 0

    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # pragma: no cover
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        raise SystemExit(1)
