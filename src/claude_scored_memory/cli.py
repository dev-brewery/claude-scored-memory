"""Top-level CLI for claude-scored-memory.

Usage:
    claude-scored-memory install
    claude-scored-memory uninstall
    claude-scored-memory doctor
    claude-scored-memory hook user-prompt-submit   # invoked by Claude Code
    claude-scored-memory hook stop                 # invoked by Claude Code
    claude-scored-memory stats
    claude-scored-memory list [--category X] [--limit N]
    claude-scored-memory show <id>
    claude-scored-memory query "<text>"
    claude-scored-memory suppress <id> [--note TEXT]
    claude-scored-memory archive [--stale-days N]
    claude-scored-memory rules validate
    claude-scored-memory tail
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_config


def _cmd_install(_: argparse.Namespace) -> int:
    from .install import install  # noqa: PLC0415

    return install()


def _cmd_uninstall(_: argparse.Namespace) -> int:
    from .install import uninstall  # noqa: PLC0415

    return uninstall()


def _cmd_doctor(_: argparse.Namespace) -> int:
    from .doctor import doctor  # noqa: PLC0415

    return doctor()


def _cmd_hook(args: argparse.Namespace) -> int:
    if args.event == "user-prompt-submit":
        from .hooks.user_prompt_submit import main as upsub_main  # noqa: PLC0415

        return upsub_main()
    if args.event == "stop":
        from .hooks.stop import main as stop_main  # noqa: PLC0415

        return stop_main()
    print(f"unknown hook event: {args.event}", file=sys.stderr)
    return 2


def _cmd_stats(_: argparse.Namespace) -> int:
    from ._vendored.store import ComplianceMemory  # noqa: PLC0415

    config = load_config()
    mem = ComplianceMemory(config.root)
    print(json.dumps(mem.stats(), indent=2))
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    from ._vendored.store import ComplianceMemory  # noqa: PLC0415

    config = load_config()
    mem = ComplianceMemory(config.root)
    items = mem.list_violations(category=args.category, limit=args.limit)
    print(json.dumps(items, indent=2))
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    from ._vendored.store import ComplianceMemory  # noqa: PLC0415

    config = load_config()
    mem = ComplianceMemory(config.root)
    item = mem.get(args.id)
    if item is None:
        print(json.dumps({"not_found": True, "id": args.id}))
        return 1
    item["score"] = round(mem.calculate_violation_score(_to_violation(item)), 4)
    print(json.dumps(item, indent=2))
    return 0


def _to_violation(d):
    from ._vendored.models import ComplianceViolation  # noqa: PLC0415

    return ComplianceViolation(
        id=d["id"],
        rule_id=d["rule_id"],
        pattern=d["pattern"],
        context=d["context"],
        category=d["category"],
        severity=float(d["severity"]),
        frequency=int(d["frequency"]),
        first_seen_at=d["first_seen_at"],
        last_seen_at=d["last_seen_at"],
        embedding_id=d.get("embedding_id"),
        archived_at=d.get("archived_at"),
        suppressed=bool(d.get("suppressed", False)),
        suppress_note=d.get("suppress_note"),
    )


def _cmd_query(args: argparse.Namespace) -> int:
    from ._vendored.tools import compliance_build_prompt_context  # noqa: PLC0415

    config = load_config()
    block = compliance_build_prompt_context(
        current_context=args.text,
        top_k=config.top_k,
        min_score=config.min_score,
        root=config.root,
    )
    if not block:
        print("(no violations relevant to that context)")
        return 0
    print(block)
    return 0


def _cmd_suppress(args: argparse.Namespace) -> int:
    from ._vendored.store import ComplianceMemory  # noqa: PLC0415

    config = load_config()
    mem = ComplianceMemory(config.root)
    result = mem.suppress(args.id, note=args.note)
    print(json.dumps(result, indent=2))
    return 0 if result.get("status") == "ok" else 1


def _cmd_archive(args: argparse.Namespace) -> int:
    from ._vendored.store import ComplianceMemory  # noqa: PLC0415

    config = load_config()
    mem = ComplianceMemory(config.root)
    result = mem.archive_stale(days=args.stale_days)
    print(json.dumps(result, indent=2))
    return 0


def _cmd_rules(args: argparse.Namespace) -> int:
    from ._vendored.rules import load_rules  # noqa: PLC0415

    config = load_config()
    if args.rules_action == "validate":
        if not config.rules_path.exists():
            print(f"rules file does not exist: {config.rules_path}")
            return 1
        try:
            rules = load_rules(config.rules_path)
        except Exception as exc:
            print(f"failed to parse {config.rules_path}: {exc}")
            return 1
        print(f"{config.rules_path}: {len(rules)} rule(s) loaded")
        for r in rules:
            print(f"  - {r.id}  (category={r.category}, severity={r.severity}, patterns={len(r.detection_patterns)})")
        return 0
    print(f"unknown rules subcommand: {args.rules_action}", file=sys.stderr)
    return 2


def _cmd_tail(_: argparse.Namespace) -> int:
    import subprocess  # noqa: PLC0415

    config = load_config()
    if not config.log_path.exists():
        print(f"log file does not exist yet: {config.log_path}")
        return 0
    try:
        subprocess.run(["tail", "-f", str(config.log_path)])
    except KeyboardInterrupt:
        pass
    except FileNotFoundError:
        # No `tail` binary — fall back to a simple reader.
        with config.log_path.open("r", encoding="utf-8") as f:
            for line in f:
                sys.stdout.write(line)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="claude-scored-memory")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("install", help="Install hooks into ~/.claude/settings.json")
    sub.add_parser("uninstall", help="Remove hooks from ~/.claude/settings.json")
    sub.add_parser("doctor", help="End-to-end health check")

    hook = sub.add_parser("hook", help="Hook entrypoint (called by Claude Code)")
    hook.add_argument("event", choices=["user-prompt-submit", "stop"])

    sub.add_parser("stats", help="Show violation counts by category")

    lst = sub.add_parser("list", help="List violations")
    lst.add_argument("--category", default=None)
    lst.add_argument("--limit", type=int, default=50)

    show = sub.add_parser("show", help="Show a single violation by id")
    show.add_argument("id")

    query = sub.add_parser("query", help="Dry-run the prompt-context builder")
    query.add_argument("text")

    sup = sub.add_parser("suppress", help="Suppress a violation by id")
    sup.add_argument("id")
    sup.add_argument("--note", default=None)

    arc = sub.add_parser("archive", help="Archive violations not seen for N days")
    arc.add_argument("--stale-days", type=int, default=30)

    rules = sub.add_parser("rules", help="Rule operations")
    rules.add_argument("rules_action", choices=["validate"])

    sub.add_parser("tail", help="tail -f the bridge log")

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "install": _cmd_install,
        "uninstall": _cmd_uninstall,
        "doctor": _cmd_doctor,
        "hook": _cmd_hook,
        "stats": _cmd_stats,
        "list": _cmd_list,
        "show": _cmd_show,
        "query": _cmd_query,
        "suppress": _cmd_suppress,
        "archive": _cmd_archive,
        "rules": _cmd_rules,
        "tail": _cmd_tail,
    }
    fn = dispatch.get(args.command)
    if fn is None:
        parser.error(f"unknown command: {args.command}")
    return fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
