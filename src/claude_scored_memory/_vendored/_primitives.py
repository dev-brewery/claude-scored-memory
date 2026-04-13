"""
Vendored primitives from ClawMemory (MIT, Nattapong).

Extracted verbatim from:
- clawmemory/store.py       — DIMS, _tokenize, _stable_hash, _embed, _cosine
- clawmemory/commitments.py — _now_utc, _iso, _parse_iso

These helpers have zero third-party dependencies. Vendoring them here severs
the clawmemory dependency graph so this package can be published independently.

Upstream license: MIT (see clawmemory/pyproject.toml — `license = { text = "MIT" }`).
"""
from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone

DIMS = 128


def _tokenize(text: str) -> list[str]:
    cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
    return [t for t in cleaned.split() if t]


def _stable_hash(token: str) -> int:
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _embed(text: str, dims: int = DIMS) -> list[float]:
    vec = [0.0] * dims
    tokens = _tokenize(text)
    if not tokens:
        return vec
    for tok in tokens:
        idx = _stable_hash(tok) % dims
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None = None) -> str:
    src = dt or _now_utc()
    if src.tzinfo is None:
        src = src.replace(tzinfo=timezone.utc)
    return src.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
