"""Typed records used by StrideTrial."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

Direction = Literal["lower", "higher"]


@dataclass(frozen=True, slots=True)
class MetricSpec:
    key: str
    label: str
    unit: str
    direction: Direction


@dataclass(frozen=True, slots=True)
class RunRecord:
    condition: str
    block: str
    scene: str
    order: int | None
    report_path: Path
    source_hash: str
    duration_s: float
    profile: str
    tool_version: str
    topic_signature: str
    metrics: dict[str, float | None]
    error_finding_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AuditItem:
    id: str
    severity: Literal["info", "warning", "error"]
    message: str
    evidence: tuple[str, ...] = ()


JsonObject = dict[str, Any]

