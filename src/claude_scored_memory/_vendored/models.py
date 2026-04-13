# Vendored from Scored-Memory (scored_memory/models.py).
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class ComplianceViolation:
    """A tracked behavioral violation with frequency/recency/severity scoring."""

    id: str
    rule_id: str
    pattern: str
    context: str
    category: str
    severity: float
    frequency: int
    first_seen_at: str
    last_seen_at: str
    embedding_id: str | None
    archived_at: str | None
    suppressed: bool
    suppress_note: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "rule_id": self.rule_id,
            "pattern": self.pattern,
            "context": self.context,
            "category": self.category,
            "severity": self.severity,
            "frequency": self.frequency,
            "first_seen_at": self.first_seen_at,
            "last_seen_at": self.last_seen_at,
            "embedding_id": self.embedding_id,
            "archived_at": self.archived_at,
            "suppressed": self.suppressed,
            "suppress_note": self.suppress_note,
        }

    @classmethod
    def from_row(cls, row: tuple) -> ComplianceViolation:
        return cls(
            id=row[0],
            rule_id=row[1],
            pattern=row[2],
            context=row[3],
            category=row[4],
            severity=float(row[5]),
            frequency=int(row[6]),
            first_seen_at=row[7],
            last_seen_at=row[8],
            embedding_id=row[9],
            archived_at=row[10],
            suppressed=bool(row[11]),
            suppress_note=row[12],
        )


@dataclass(slots=True)
class ComplianceRule:
    """A rule definition loaded from YAML."""

    id: str
    category: str
    severity: float
    description: str
    detection_patterns: list[str]
    context_keywords: list[str]

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ComplianceRule:
        return cls(
            id=str(d["id"]),
            category=str(d.get("category", "behavior")),
            severity=float(d.get("severity", 1.0)),
            description=str(d.get("description", "")),
            detection_patterns=list(d.get("detection_patterns", [])),
            context_keywords=list(d.get("context_keywords", [])),
        )
