"""Reverse-tail a Claude Code transcript JSONL file for the last assistant turn.

Transcript format (confirmed against real session files):
  - One JSON object per line.
  - Each line has `type`: "user" | "assistant" | "file-history-snapshot" | ...
  - Assistant lines have `message.content[]` (each entry `{type: "text", text}`
    or `{type: "tool_use", ...}`) and `message.stop_reason`.
  - Interrupted/aborted partials appear as `message.model == "<synthetic>"`
    with empty `stop_sequence` — filter these out; they never reached the user.

We read the file in reverse (seek-and-chunk from EOF) so even multi-MB
transcripts finish in a handful of KB of IO.
"""
from __future__ import annotations

import json
from pathlib import Path

_CHUNK = 64 * 1024


def _reverse_lines(path: Path):
    """Yield lines from the end of a file toward the beginning.

    Tolerates a truncated final line (transcript may be mid-write when the
    Stop hook fires). Yields complete lines only.
    """
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        if size == 0:
            return
        pos = size
        leftover = b""
        while pos > 0:
            read_size = min(_CHUNK, pos)
            pos -= read_size
            f.seek(pos)
            chunk = f.read(read_size) + leftover
            lines = chunk.split(b"\n")
            # First fragment may be a partial line; save for next iteration.
            leftover = lines[0]
            for line in reversed(lines[1:]):
                if line:
                    yield line.decode("utf-8", errors="replace")
        if leftover:
            yield leftover.decode("utf-8", errors="replace")


def _extract_assistant_text(message: dict) -> str:
    """Concatenate all text blocks from an assistant message, skipping tool_use."""
    content = message.get("content") or []
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            text = block.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def find_last_assistant_text(transcript_path: str | Path) -> str | None:
    """Return the most-recent complete assistant turn's concatenated text.

    Filters out:
      - Non-assistant rows (user, snapshots, etc.)
      - Interrupted partials (message.model == "<synthetic>")
      - Pure-tool_use turns (no text blocks) — returns None if top match has no text

    Returns None if no suitable assistant turn is found (empty transcript,
    subagent-only session, or the only turns are synthetic).
    """
    path = Path(transcript_path)
    if not path.exists():
        return None

    for raw_line in _reverse_lines(path):
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            row = json.loads(raw_line)
        except json.JSONDecodeError:
            # Truncated mid-write line — skip and keep scanning backward.
            continue
        if not isinstance(row, dict):
            continue
        if row.get("type") != "assistant":
            continue

        message = row.get("message")
        if not isinstance(message, dict):
            continue

        model = message.get("model")
        if model == "<synthetic>":
            # Interrupted turn — text never reached the user.
            continue

        # This is the last real assistant turn. Extract text (may be empty
        # for pure-tool_use turns).
        text = _extract_assistant_text(message)
        return text if text else None

    return None
