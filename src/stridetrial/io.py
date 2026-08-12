"""Manifest and StrideLIO report loading."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast

from .metrics import METRICS, extract_metrics
from .types import JsonObject, RunRecord


def canonical_hash(payload: JsonObject) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def load_json(path: Path) -> JsonObject:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return cast(JsonObject, value)


def validate_manifest(manifest: JsonObject) -> None:
    if manifest.get("schema_version") != "1.0":
        raise ValueError("Manifest schema_version must be 1.0")
    experiment = manifest.get("experiment")
    if not isinstance(experiment, dict):
        raise ValueError("Manifest requires an experiment object")
    baseline = str(experiment.get("baseline", "")).strip()
    candidate = str(experiment.get("candidate", "")).strip()
    if not baseline or not candidate or baseline == candidate:
        raise ValueError("Experiment requires two distinct baseline and candidate labels")
    metric = str(experiment.get("primary_metric", ""))
    if metric not in METRICS:
        raise ValueError(f"Unsupported primary metric: {metric}")
    threshold = experiment.get("minimum_practical_effect")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or float(threshold) <= 0:
        raise ValueError("minimum_practical_effect must be a positive number")
    runs = manifest.get("runs")
    if not isinstance(runs, list) or not runs:
        raise ValueError("Manifest requires a non-empty runs list")


def _topic_signature(report: JsonObject) -> str:
    selected = report.get("topic_selection", {})
    if not isinstance(selected, dict):
        selected = {}
    kept = {
        key: selected.get(key)
        for key in ("cloud_topic", "imu_topic", "pose_topic", "tf_parent", "tf_child")
    }
    return json.dumps(kept, sort_keys=True, separators=(",", ":"))


def load_run(manifest_path: Path, entry: JsonObject) -> RunRecord:
    report_value = entry.get("report")
    if not isinstance(report_value, str) or not report_value.strip():
        raise ValueError("Every run requires a report path")
    report_path = (manifest_path.parent / report_value).resolve()
    report = load_json(report_path)
    if report.get("schema_version") != "1.0" or report.get("tool", {}).get("name") != "StrideLIO":
        raise ValueError(f"Not a StrideLIO v1 report: {report_path}")
    source_hash = str(report.get("source", {}).get("sha256", "")).strip()
    if not source_hash:
        raise ValueError(f"StrideLIO report has no source hash: {report_path}")
    findings = report.get("findings", [])
    if not isinstance(findings, list):
        findings = []
    error_ids = tuple(
        str(item.get("id", "UNKNOWN_ERROR"))
        for item in findings
        if isinstance(item, dict) and item.get("severity") == "error"
    )
    order_value = entry.get("order")
    order = int(order_value) if isinstance(order_value, int) and not isinstance(order_value, bool) else None
    return RunRecord(
        condition=str(entry.get("condition", "")).strip(),
        block=str(entry.get("block", "")).strip(),
        scene=str(entry.get("scene", "")).strip(),
        order=order,
        report_path=report_path,
        source_hash=source_hash,
        duration_s=float(report.get("source", {}).get("duration_s", 0.0)),
        profile=str(report.get("profile", "")),
        tool_version=str(report.get("tool", {}).get("version", "")),
        topic_signature=_topic_signature(report),
        metrics=extract_metrics(report),
        error_finding_ids=error_ids,
    )


def load_manifest(path: Path) -> tuple[JsonObject, list[RunRecord]]:
    manifest = load_json(path)
    validate_manifest(manifest)
    raw_runs = manifest["runs"]
    runs = [load_run(path, cast(JsonObject, entry)) for entry in raw_runs if isinstance(entry, dict)]
    if len(runs) != len(raw_runs):
        raise ValueError("Every runs entry must be a JSON object")
    return manifest, runs
