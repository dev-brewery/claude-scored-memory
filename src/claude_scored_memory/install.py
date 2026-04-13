"""Install and uninstall claude-scored-memory hooks into ~/.claude/settings.json.

Design notes:
- Idempotent: running install twice is a no-op on the second run.
- Merges: if the user already has a UserPromptSubmit/Stop hook entry, we
  append ours to the array rather than overwriting.
- Never clobbers user data: existing config.toml, rules YAML, and the DB
  are left alone. Install creates missing files only.
- Uninstall removes our hook entries from settings.json but keeps the
  state dir intact; prints the path for manual cleanup.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from .config import DEFAULT_CONFIG_PATH, DEFAULT_CONFIG_TOML, DEFAULT_ROOT, load_config

SETTINGS_PATH = Path.home() / ".claude" / "settings.json"

RULES_STUB = """\
# claude-scored-memory rules file
#
# This file is intentionally empty. Author your own rules to start scoring
# assistant responses against them. See docs/writing-rules.md in the package
# for the format and docs/example-rules/ for copy-paste starting points.
#
# Minimal structure once you have rules:
#
# rules:
#   - id: behavior.example
#     category: behavior
#     severity: 1.0
#     description: "..."
#     detection_patterns:
#       - "pattern one"
#       - "pattern two"

rules: []
"""

UPSUB_HOOK = {
    "matcher": "",
    "hooks": [
        {
            "type": "command",
            "command": "claude-scored-memory hook user-prompt-submit",
            "timeout": 3,
        }
    ],
}

STOP_HOOK = {
    "matcher": "",
    "hooks": [
        {
            "type": "command",
            "command": "claude-scored-memory hook stop",
            "timeout": 5,
        }
    ],
}


def _write_if_absent(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def _init_db(db_path: Path) -> None:
    """Create the compliance.sqlite3 file by importing the vendored store."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Let ComplianceMemory create the schema + WAL pragma.
    from ._vendored.store import ComplianceMemory  # noqa: PLC0415

    ComplianceMemory(db_path.parent)


def _has_matching_command_hook(entries: list, command_needle: str) -> bool:
    """Check whether the UserPromptSubmit/Stop array already contains our hook."""
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for h in entry.get("hooks") or []:
            if isinstance(h, dict) and command_needle in str(h.get("command", "")):
                return True
    return False


def _merge_hooks_into_settings() -> tuple[bool, bool]:
    """Merge our hook entries into ~/.claude/settings.json.

    Returns (upsub_added, stop_added) — whether each hook was newly added.
    """
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)

    if SETTINGS_PATH.exists():
        try:
            settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SystemExit(
                f"Refusing to touch {SETTINGS_PATH}: invalid JSON ({exc}). "
                "Fix the file by hand or move it out of the way, then re-run install."
            )
        if not isinstance(settings, dict):
            raise SystemExit(f"Refusing to touch {SETTINGS_PATH}: top level is not an object.")
    else:
        settings = {}

    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise SystemExit(f"Refusing to touch {SETTINGS_PATH}: 'hooks' is not an object.")

    upsub = hooks.setdefault("UserPromptSubmit", [])
    if not isinstance(upsub, list):
        raise SystemExit(f"Refusing to touch {SETTINGS_PATH}: 'hooks.UserPromptSubmit' is not a list.")

    stop = hooks.setdefault("Stop", [])
    if not isinstance(stop, list):
        raise SystemExit(f"Refusing to touch {SETTINGS_PATH}: 'hooks.Stop' is not a list.")

    upsub_added = False
    if not _has_matching_command_hook(upsub, "claude-scored-memory hook user-prompt-submit"):
        upsub.append(UPSUB_HOOK)
        upsub_added = True

    stop_added = False
    if not _has_matching_command_hook(stop, "claude-scored-memory hook stop"):
        stop.append(STOP_HOOK)
        stop_added = True

    if upsub_added or stop_added:
        SETTINGS_PATH.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

    return upsub_added, stop_added


def install() -> int:
    """Run the full install flow."""
    config = load_config()

    DEFAULT_ROOT.mkdir(parents=True, exist_ok=True)

    wrote_config = _write_if_absent(DEFAULT_CONFIG_PATH, DEFAULT_CONFIG_TOML)
    wrote_rules = _write_if_absent(config.rules_path, RULES_STUB)

    _init_db(config.db_path)

    upsub_added, stop_added = _merge_hooks_into_settings()

    print("claude-scored-memory installed")
    print(f"  state dir:   {DEFAULT_ROOT}")
    print(f"  config:      {DEFAULT_CONFIG_PATH}  {'[created]' if wrote_config else '[exists]'}")
    print(f"  rules file:  {config.rules_path}  {'[created]' if wrote_rules else '[exists]'}")
    print(f"  database:    {config.db_path}")
    print(f"  settings:    {SETTINGS_PATH}")
    print(f"    UserPromptSubmit hook: {'[added]' if upsub_added else '[already present]'}")
    print(f"    Stop hook:             {'[added]' if stop_added else '[already present]'}")
    print()
    print("Next steps:")
    print(f"  1. Author rules in  {config.rules_path}")
    print("     (See the docs/example-rules/ directory in the package for starting points.)")
    print("  2. Restart any running Claude Code sessions to pick up the new hooks.")
    print("  3. Run  claude-scored-memory doctor  to verify end-to-end.")
    return 0


def uninstall() -> int:
    """Remove our hook entries from ~/.claude/settings.json. Never deletes user data."""
    if not SETTINGS_PATH.exists():
        print(f"No settings file at {SETTINGS_PATH}; nothing to remove.")
        _print_state_dir_notice()
        return 0

    try:
        settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"Could not parse {SETTINGS_PATH}. Leaving it alone.")
        _print_state_dir_notice()
        return 1

    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        print("No hooks to remove.")
        _print_state_dir_notice()
        return 0

    changed = False
    for event_name, needle in (
        ("UserPromptSubmit", "claude-scored-memory hook user-prompt-submit"),
        ("Stop", "claude-scored-memory hook stop"),
    ):
        arr = hooks.get(event_name)
        if not isinstance(arr, list):
            continue
        new_arr = []
        for entry in arr:
            if not isinstance(entry, dict):
                new_arr.append(entry)
                continue
            entry_hooks = entry.get("hooks") or []
            filtered = [
                h for h in entry_hooks
                if not (isinstance(h, dict) and needle in str(h.get("command", "")))
            ]
            if filtered:
                new_entry = dict(entry)
                new_entry["hooks"] = filtered
                new_arr.append(new_entry)
            # If filtered is empty, drop this entry entirely.
            if len(filtered) != len(entry_hooks):
                changed = True
        hooks[event_name] = new_arr

    if changed:
        SETTINGS_PATH.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
        print(f"Removed claude-scored-memory hook entries from {SETTINGS_PATH}.")
    else:
        print(f"No claude-scored-memory hook entries found in {SETTINGS_PATH}.")

    _print_state_dir_notice()
    return 0


def _print_state_dir_notice() -> None:
    print()
    print("User data (violations DB, rules, logs) left in place at:")
    print(f"  {DEFAULT_ROOT}")
    print("Delete it by hand if you want a clean slate.")
