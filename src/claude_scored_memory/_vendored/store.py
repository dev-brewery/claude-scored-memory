# Vendored from Scored-Memory (scored_memory/store.py).
#
# Changes from upstream:
# - Import `_embed`/`_cosine`/`_iso`/`_now_utc`/`_parse_iso` from ._primitives
#   instead of `clawmemory.store` / `clawmemory.commitments`.
# - `initialize()` enables SQLite WAL mode for safer concurrent access from
#   multiple Claude Code sessions sharing the same store.
from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

from ._primitives import _cosine, _embed, _iso, _now_utc, _parse_iso
from .models import ComplianceViolation

_SCHEMA = """\
CREATE TABLE IF NOT EXISTS compliance_violations (
    id TEXT PRIMARY KEY,
    rule_id TEXT NOT NULL,
    pattern TEXT NOT NULL,
    context TEXT NOT NULL,
    category TEXT NOT NULL,
    severity REAL DEFAULT 1.0,
    frequency INTEGER DEFAULT 1,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    embedding_id TEXT,
    archived_at TEXT,
    suppressed INTEGER DEFAULT 0,
    suppress_note TEXT,
    UNIQUE(rule_id, pattern)
);
CREATE INDEX IF NOT EXISTS idx_cv_rule_id ON compliance_violations(rule_id);
CREATE INDEX IF NOT EXISTS idx_cv_category ON compliance_violations(category);
CREATE INDEX IF NOT EXISTS idx_cv_last_seen ON compliance_violations(last_seen_at);
"""


def _safe_prompt_text(text: str) -> str:
    """Strip XML-unsafe chars from text destined for prompt injection."""
    return text.replace("<", "&lt;").replace(">", "&gt;")


def build_prompt_context(violations: list[dict[str, Any]], max_items: int = 5) -> str:
    """Format ranked violations as an XML block for system prompt injection."""
    if not violations:
        return ""

    lines = [
        "<compliance-violations>",
        "Active behavioral violations — review before acting.",
    ]
    for idx, v in enumerate(violations[:max_items], start=1):
        rule_id = v.get("rule_id", "unknown")
        freq = v.get("frequency", 1)
        severity = v.get("severity", 1.0)
        score = v.get("score", 0.0)
        pattern = _safe_prompt_text(str(v.get("pattern", "")))
        lines.append(
            f"{idx}. [{rule_id}] (count: {freq}, severity: {severity}, score: {score:.2f}) {pattern}"
        )
    lines.append("</compliance-violations>")
    return "\n".join(lines)


class ComplianceMemory:
    """Violation store with SQLite metadata + hashed embedding similarity."""

    def __init__(self, root: str | Path = "memory") -> None:
        self.root = Path(root)
        self.db_path = self.root / "compliance.sqlite3"
        self._embeddings: dict[str, list[float]] = {}
        self.initialize()

    def initialize(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(self.db_path))
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(_SCHEMA)
        finally:
            con.close()
        self._load_embeddings()

    def _con(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _load_embeddings(self) -> None:
        """Load all active violation texts and rebuild in-memory embeddings."""
        self._embeddings = {}
        con = self._con()
        try:
            rows = con.execute(
                "SELECT id, pattern || ' ' || context FROM compliance_violations "
                "WHERE archived_at IS NULL AND suppressed = 0"
            ).fetchall()
            for vid, text in rows:
                self._embeddings[vid] = _embed(text)
        finally:
            con.close()

    def store_violation(
        self,
        rule_id: str,
        pattern: str,
        context: str,
        severity: float = 1.0,
        category: str = "behavior",
    ) -> dict[str, Any]:
        """Store or update a violation. Upserts on (rule_id, pattern)."""
        now = _iso()
        vid = str(uuid4())
        con = self._con()
        try:
            con.execute(
                """INSERT INTO compliance_violations
                   (id, rule_id, pattern, context, category, severity,
                    frequency, first_seen_at, last_seen_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                   ON CONFLICT(rule_id, pattern) DO UPDATE SET
                       frequency = frequency + 1,
                       last_seen_at = excluded.last_seen_at,
                       context = excluded.context,
                       archived_at = NULL
                """,
                (vid, rule_id, pattern, context, category, severity, now, now),
            )
            con.commit()
            row = con.execute(
                "SELECT * FROM compliance_violations WHERE rule_id = ? AND pattern = ?",
                (rule_id, pattern),
            ).fetchone()
        finally:
            con.close()

        if row:
            violation = ComplianceViolation.from_row(row)
            self._embeddings[violation.id] = _embed(f"{pattern} {context}")
            return {"status": "stored", "id": violation.id, "frequency": violation.frequency}

        return {"status": "stored", "id": vid, "frequency": 1}

    def query_relevant_violations(
        self,
        context: str,
        top_k: int = 5,
        min_score: float = 0.3,
    ) -> list[dict[str, Any]]:
        """Find violations semantically similar to context, ranked by composite score."""
        query_vec = _embed(context)

        similarities: dict[str, float] = {}
        for vid, vec in self._embeddings.items():
            sim = _cosine(query_vec, vec)
            if sim > 0.0:
                similarities[vid] = sim

        if not similarities:
            return []

        con = self._con()
        try:
            placeholders = ",".join("?" for _ in similarities)
            rows = con.execute(
                f"SELECT * FROM compliance_violations WHERE id IN ({placeholders}) "
                "AND archived_at IS NULL AND suppressed = 0",
                list(similarities.keys()),
            ).fetchall()
        finally:
            con.close()

        results = []
        for row in rows:
            v = ComplianceViolation.from_row(row)
            composite = self.calculate_violation_score(v)
            relevance = similarities.get(v.id, 0.0)
            final_score = composite * relevance
            if final_score >= min_score:
                d = v.to_dict()
                d["score"] = round(final_score, 4)
                d["relevance"] = round(relevance, 4)
                results.append(d)

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def calculate_violation_score(self, violation: ComplianceViolation) -> float:
        """Score = min(freq, 10)/10 * 2^(-days_since/7) * severity."""
        freq_weight = min(violation.frequency, 10) / 10.0

        now = _now_utc()
        last_seen = _parse_iso(violation.last_seen_at)
        days_since = max(0.0, (now - last_seen).total_seconds() / 86400.0)
        recency_weight = math.pow(2.0, -days_since / 7.0)

        severity_weight = violation.severity

        return freq_weight * recency_weight * severity_weight

    def get(self, violation_id: str) -> dict[str, Any] | None:
        con = self._con()
        try:
            row = con.execute(
                "SELECT * FROM compliance_violations WHERE id = ?",
                (violation_id,),
            ).fetchone()
        finally:
            con.close()
        if row is None:
            return None
        return ComplianceViolation.from_row(row).to_dict()

    def list_violations(
        self,
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        con = self._con()
        try:
            if category:
                rows = con.execute(
                    "SELECT * FROM compliance_violations WHERE category = ? "
                    "AND archived_at IS NULL ORDER BY last_seen_at DESC LIMIT ?",
                    (category, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM compliance_violations "
                    "WHERE archived_at IS NULL ORDER BY last_seen_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        finally:
            con.close()
        return [ComplianceViolation.from_row(r).to_dict() for r in rows]

    def stats(self) -> dict[str, Any]:
        con = self._con()
        try:
            total = con.execute("SELECT COUNT(*) FROM compliance_violations").fetchone()[0]
            active = con.execute(
                "SELECT COUNT(*) FROM compliance_violations WHERE archived_at IS NULL"
            ).fetchone()[0]
            archived = total - active
            suppressed = con.execute(
                "SELECT COUNT(*) FROM compliance_violations WHERE suppressed = 1"
            ).fetchone()[0]
            cats = con.execute(
                "SELECT category, COUNT(*) FROM compliance_violations "
                "WHERE archived_at IS NULL GROUP BY category"
            ).fetchall()
        finally:
            con.close()
        return {
            "total": total,
            "active": active,
            "archived": archived,
            "suppressed": suppressed,
            "by_category": {cat: cnt for cat, cnt in cats},
        }

    def archive_stale(self, days: int = 30) -> dict[str, Any]:
        """Archive violations not seen for `days` days."""
        from datetime import timedelta

        now = _now_utc()
        cutoff = _iso(now - timedelta(days=days))
        con = self._con()
        try:
            cur = con.execute(
                "UPDATE compliance_violations SET archived_at = ? "
                "WHERE last_seen_at < ? AND archived_at IS NULL",
                (_iso(now), cutoff),
            )
            con.commit()
            count = cur.rowcount
        finally:
            con.close()
        if count > 0:
            self._load_embeddings()
        return {"status": "ok", "archived_count": count}

    def suppress(self, violation_id: str, note: str | None = None) -> dict[str, Any]:
        con = self._con()
        try:
            cur = con.execute(
                "UPDATE compliance_violations SET suppressed = 1, suppress_note = ? WHERE id = ?",
                (note, violation_id),
            )
            con.commit()
            if cur.rowcount == 0:
                return {"status": "not_found", "id": violation_id}
        finally:
            con.close()
        self._embeddings.pop(violation_id, None)
        return {"status": "ok", "id": violation_id}

    def count(self) -> int:
        con = self._con()
        try:
            return con.execute("SELECT COUNT(*) FROM compliance_violations").fetchone()[0]
        finally:
            con.close()
