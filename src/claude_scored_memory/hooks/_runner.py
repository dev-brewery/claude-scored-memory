"""Shared subprocess runner for invoking the vendored bridge.

Spawns a Python subprocess running `claude_scored_memory._vendored.bridge`
with the given command. Reads bridge stdout, returns parsed JSON or None
on error. Never raises — fail-open is the whole point of this module.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from ..config import Config
from ._log import log_event


def run_bridge(
    config: Config,
    command: str,
    payload: dict[str, Any],
) -> dict[str, Any] | None:
    """Call the vendored bridge subprocess. Returns parsed JSON or None on failure."""
    # Prefer the interpreter that's actually running us (pipx venv python),
    # falling back to config.python_bin if we can't figure it out.
    python_exe = sys.executable or config.python_bin

    args = [
        python_exe,
        "-m",
        "claude_scored_memory._vendored.bridge",
        command,
        "--root",
        str(config.root),
    ]

    try:
        proc = subprocess.run(
            args,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=config.timeout_ms / 1000.0,
        )
    except subprocess.TimeoutExpired:
        log_event(config, command, {"error": "timeout"})
        return None
    except (OSError, ValueError) as exc:
        log_event(config, command, {"error": f"spawn_failed: {exc}"})
        return None

    if proc.returncode != 0:
        log_event(
            config,
            command,
            {"error": "bridge_nonzero", "returncode": proc.returncode, "stderr": proc.stderr[:500]},
        )
        return None

    stdout = proc.stdout.strip()
    if not stdout:
        return None
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as exc:
        log_event(config, command, {"error": f"bad_json: {exc}", "stdout": stdout[:500]})
        return None
