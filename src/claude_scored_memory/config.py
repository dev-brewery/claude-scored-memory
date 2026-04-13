"""Config loader for claude-scored-memory.

Source of truth is ~/.claude/scored-memory/config.toml, with environment
variable overrides for per-project scoping via Claude Code's project-level
`env` block in .claude/settings.json.

Env always beats the file. `SCORED_MEMORY_DISABLE=1` short-circuits all hooks.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path.home() / ".claude" / "scored-memory"
DEFAULT_CONFIG_PATH = DEFAULT_ROOT / "config.toml"

DEFAULT_CONFIG_TOML = """\
# claude-scored-memory configuration
# See: https://github.com/openclaw/claude-scored-memory

[storage]
root       = "~/.claude/scored-memory"
rules_path = "~/.claude/scored-memory/compliance-rules.yaml"

[query]
top_k            = 5
min_score        = 0.05
max_prompt_chars = 2000

[bridge]
python_bin = "python3"
timeout_ms = 2500

[logging]
enabled = true
path    = "~/.claude/scored-memory/logs/bridge.log"
level   = "info"
"""


def _expand(path_str: str) -> Path:
    return Path(os.path.expanduser(os.path.expandvars(path_str)))


@dataclass(slots=True)
class Config:
    root: Path
    rules_path: Path
    top_k: int = 5
    min_score: float = 0.05
    max_prompt_chars: int = 2000
    python_bin: str = "python3"
    timeout_ms: int = 2500
    logging_enabled: bool = True
    log_path: Path = field(default_factory=lambda: DEFAULT_ROOT / "logs" / "bridge.log")
    log_level: str = "info"
    disabled: bool = False

    @property
    def db_path(self) -> Path:
        return self.root / "compliance.sqlite3"


def _read_toml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError):
        return {}


def load_config(config_path: Path | None = None) -> Config:
    """Load config from TOML file and apply environment overrides."""
    path = config_path or DEFAULT_CONFIG_PATH
    data = _read_toml(path)

    storage = data.get("storage", {}) if isinstance(data.get("storage"), dict) else {}
    query = data.get("query", {}) if isinstance(data.get("query"), dict) else {}
    bridge = data.get("bridge", {}) if isinstance(data.get("bridge"), dict) else {}
    logging = data.get("logging", {}) if isinstance(data.get("logging"), dict) else {}

    root = _expand(storage.get("root", str(DEFAULT_ROOT)))
    rules_path = _expand(
        storage.get("rules_path", str(DEFAULT_ROOT / "compliance-rules.yaml"))
    )
    top_k = int(query.get("top_k", 5))
    min_score = float(query.get("min_score", 0.05))
    max_prompt_chars = int(query.get("max_prompt_chars", 2000))
    python_bin = str(bridge.get("python_bin", "python3"))
    timeout_ms = int(bridge.get("timeout_ms", 2500))
    logging_enabled = bool(logging.get("enabled", True))
    log_path = _expand(logging.get("path", str(DEFAULT_ROOT / "logs" / "bridge.log")))
    log_level = str(logging.get("level", "info"))

    # Environment overrides
    if env_root := os.environ.get("SCORED_MEMORY_ROOT"):
        root = _expand(env_root)
    if env_rules := os.environ.get("SCORED_MEMORY_RULES"):
        rules_path = _expand(env_rules)
    if env_top_k := os.environ.get("SCORED_MEMORY_TOP_K"):
        try:
            top_k = int(env_top_k)
        except ValueError:
            pass
    if env_min_score := os.environ.get("SCORED_MEMORY_MIN_SCORE"):
        try:
            min_score = float(env_min_score)
        except ValueError:
            pass
    if env_python := os.environ.get("SCORED_MEMORY_PYTHON"):
        python_bin = env_python
    if env_timeout := os.environ.get("SCORED_MEMORY_TIMEOUT_MS"):
        try:
            timeout_ms = int(env_timeout)
        except ValueError:
            pass

    disabled = os.environ.get("SCORED_MEMORY_DISABLE", "").strip() in ("1", "true", "yes")

    return Config(
        root=root,
        rules_path=rules_path,
        top_k=top_k,
        min_score=min_score,
        max_prompt_chars=max_prompt_chars,
        python_bin=python_bin,
        timeout_ms=timeout_ms,
        logging_enabled=logging_enabled,
        log_path=log_path,
        log_level=log_level,
        disabled=disabled,
    )
