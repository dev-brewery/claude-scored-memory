"""Structured JSON-line logging for hook events.

One line per hook invocation goes to config.log_path. This is the single
source of truth when a user asks "is the hook actually running?"
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ..config import Config


def log_event(config: Config, event: str, data: dict[str, Any]) -> None:
    if not config.logging_enabled:
        return
    try:
        config.log_path.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event,
            **data,
        }
        with config.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
    except OSError:
        # Logging failures are silent — a broken log must not break the hook.
        pass
