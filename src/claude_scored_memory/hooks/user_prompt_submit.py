"""UserPromptSubmit hook — inject ranked violations into the next turn.

Reads Claude Code's UserPromptSubmit event JSON from stdin, calls the
vendored bridge's `build_prompt_context` command, and emits the resulting
XML block as `additionalContext` via Claude Code's hookSpecificOutput.

Fail-open always: any error exits 0 with no output, logging the cause.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any

from ..config import load_config
from ._log import log_event
from ._runner import run_bridge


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
    prompt = str(event.get("prompt") or "").strip()
    if not prompt:
        return 0

    if len(prompt) > config.max_prompt_chars:
        prompt = prompt[: config.max_prompt_chars]

    t0 = time.perf_counter()
    result = run_bridge(
        config,
        "build_prompt_context",
        {
            "current_context": prompt,
            "top_k": config.top_k,
            "min_score": config.min_score,
        },
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    if result is None:
        # run_bridge already logged the failure.
        log_event(config, "user_prompt_submit", {"returned": 0, "duration_ms": elapsed_ms, "result": "bridge_failed"})
        return 0

    context_text = result.get("context") or ""
    if not context_text:
        log_event(config, "user_prompt_submit", {"returned": 0, "duration_ms": elapsed_ms})
        return 0

    output = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context_text,
        }
    }
    sys.stdout.write(json.dumps(output))
    sys.stdout.flush()

    log_event(
        config,
        "user_prompt_submit",
        {"returned": context_text.count("\n") - 1, "duration_ms": elapsed_ms},
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # pragma: no cover
        # Fail-open: never let an unhandled exception block the user's turn.
        raise SystemExit(0)
