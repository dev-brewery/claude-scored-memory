"""Health check for claude-scored-memory — verify every component end-to-end."""
from __future__ import annotations

import json
import sys

from .config import DEFAULT_CONFIG_PATH, load_config
from .hooks._runner import run_bridge
from .install import SETTINGS_PATH


def _tick(ok: bool) -> str:
    return "OK  " if ok else "FAIL"


def doctor() -> int:
    problems = 0
    config = load_config()

    print("claude-scored-memory doctor")
    print("=" * 50)

    # Python version
    py = sys.version_info
    py_ok = (py.major, py.minor) >= (3, 11)
    print(f"[{_tick(py_ok)}] python {py.major}.{py.minor}.{py.micro}")
    if not py_ok:
        problems += 1
        print("       need Python >= 3.11 for tomllib")

    # Config file
    cfg_ok = DEFAULT_CONFIG_PATH.exists()
    print(f"[{_tick(cfg_ok)}] config  {DEFAULT_CONFIG_PATH}")
    if not cfg_ok:
        problems += 1
        print("       run  claude-scored-memory install  to create it")

    # Rules file
    rules_ok = config.rules_path.exists()
    print(f"[{_tick(rules_ok)}] rules   {config.rules_path}")
    rule_count = 0
    if rules_ok:
        try:
            from ._vendored.rules import load_rules  # noqa: PLC0415

            rule_count = len(load_rules(config.rules_path))
        except Exception as exc:
            problems += 1
            print(f"       rules file failed to parse: {exc}")
        else:
            print(f"       {rule_count} rule(s) loaded")
            if rule_count == 0:
                print("       (framework installed but no rules authored yet — see docs/example-rules/)")
    else:
        problems += 1

    # Database
    db_ok = config.db_path.exists()
    print(f"[{_tick(db_ok)}] db      {config.db_path}")
    if db_ok:
        try:
            from ._vendored.store import ComplianceMemory  # noqa: PLC0415

            mem = ComplianceMemory(config.root)
            stats = mem.stats()
            print(f"       {stats['active']} active / {stats['archived']} archived / {stats['suppressed']} suppressed")
        except Exception as exc:
            problems += 1
            print(f"       db read failed: {exc}")
    else:
        problems += 1
        print("       run  claude-scored-memory install  to initialize the database")

    # Bridge smoke test
    bridge_ok = False
    if db_ok:
        result = run_bridge(
            config,
            "build_prompt_context",
            {"current_context": "doctor smoke test", "top_k": 1, "min_score": 0.05},
        )
        bridge_ok = isinstance(result, dict) and result.get("status") == "ok"
    print(f"[{_tick(bridge_ok)}] bridge  python -m claude_scored_memory._vendored.bridge")
    if not bridge_ok:
        problems += 1
        print(f"       check {config.log_path} for error details")

    # settings.json hook presence
    settings_ok = False
    upsub_present = False
    stop_present = False
    if SETTINGS_PATH.exists():
        try:
            settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            hooks = settings.get("hooks") or {}
            upsub_present = _has_hook(hooks.get("UserPromptSubmit"), "hook user-prompt-submit")
            stop_present = _has_hook(hooks.get("Stop"), "hook stop")
            settings_ok = upsub_present and stop_present
        except json.JSONDecodeError:
            pass
    print(f"[{_tick(settings_ok)}] settings  {SETTINGS_PATH}")
    if not settings_ok:
        problems += 1
        if not upsub_present:
            print("       UserPromptSubmit hook missing")
        if not stop_present:
            print("       Stop hook missing")
        print("       run  claude-scored-memory install  to wire them up")

    print("=" * 50)
    if problems == 0:
        print("all checks passed")
        if rule_count == 0:
            print("reminder: the hook runs as a no-op until you author rules")
        return 0
    print(f"{problems} problem(s) found")
    return 1


def _has_hook(arr, needle: str) -> bool:
    if not isinstance(arr, list):
        return False
    for entry in arr:
        if not isinstance(entry, dict):
            continue
        for h in entry.get("hooks") or []:
            if isinstance(h, dict) and needle in str(h.get("command", "")):
                return True
    return False
