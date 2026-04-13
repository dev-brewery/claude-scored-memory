"""Stop hook — score the most recent assistant response.

Reads Claude Code's Stop event JSON from stdin, reverse-tails the transcript
JSONL for the latest real assistant turn, and pipes the text to the vendored
bridge's `check` command. The bridge runs regex rules and upserts any hits.

Fail-open always: any error exits 0 silently.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any

from ..config import load_config
from ._log import log_event
from ._runner import run_bridge
from .transcript import find_last_assistant_text


def _read_event() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
    except OSError:
        return {}
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def main() -> int:
    config = load_config()
    if config.disabled:
        return 0

    event = _read_event()
    transcript_path = event.get("transcript_path")
    session_id = event.get("session_id", "")
    if not transcript_path:
        return 0

    text = find_last_assistant_text(transcript_path)
    if not text:
        log_event(config, "stop", {"stored": 0, "result": "no_assistant_text"})
        return 0

    if not config.rules_path.exists():
        log_event(config, "stop", {"stored": 0, "result": "no_rules_file"})
        return 0

    t0 = time.perf_counter()
    result = run_bridge(
        config,
        "check",
        {
            "text": text,
            "context": f"session:{session_id}",
            "rules_path": str(config.rules_path),
        },
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    if result is None:
        log_event(config, "stop", {"stored": 0, "duration_ms": elapsed_ms, "result": "bridge_failed"})
        return 0

    stored = int(result.get("stored", 0))
    matches = result.get("matches") or []
    log_event(
        config,
        "stop",
        {
            "stored": stored,
            "duration_ms": elapsed_ms,
            "matched_rules": [m.get("rule_id") for m in matches if isinstance(m, dict)],
        },
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # pragma: no cover
        raise SystemExit(0)
