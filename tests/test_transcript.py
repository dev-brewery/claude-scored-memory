"""Tests for the reverse-tail transcript parser."""
from pathlib import Path

from claude_scored_memory.hooks.transcript import find_last_assistant_text

FIXTURES = Path(__file__).parent / "fixtures"


def test_clean_transcript_returns_latest_text():
    text = find_last_assistant_text(FIXTURES / "transcript_clean.jsonl")
    assert text is not None
    assert "i hear you" in text.lower()
    assert "going forward" in text.lower()


def test_interrupted_turn_is_skipped():
    # The synthetic partial is the literal last line; we must skip it and
    # return the earlier clean turn instead.
    text = find_last_assistant_text(FIXTURES / "transcript_interrupted.jsonl")
    assert text == "This is a clean earlier turn."


def test_pure_tool_use_turn_returns_none():
    text = find_last_assistant_text(FIXTURES / "transcript_tooluse_only.jsonl")
    assert text is None


def test_mixed_text_and_tool_use_joins_only_text():
    text = find_last_assistant_text(FIXTURES / "transcript_mixed.jsonl")
    assert text is not None
    assert "Running a command for you" in text
    assert "That should do it" in text
    # tool_use block's input.command should NOT appear in the concatenated text.
    assert "SECRET_TOOL_INVOCATION" not in text


def test_truncated_final_line_is_tolerated():
    # The file ends with a partial JSON line. We should skip it and return
    # the earlier complete turn, not crash.
    text = find_last_assistant_text(FIXTURES / "transcript_truncated.jsonl")
    assert text == "A fully-flushed response."


def test_nonexistent_file_returns_none():
    text = find_last_assistant_text(FIXTURES / "does_not_exist.jsonl")
    assert text is None
