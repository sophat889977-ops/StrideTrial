"""Adversarial design audit and paired StrideLIO experiment comparison."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import cast

import numpy as np

from .io import canonical_hash, load_manifest
from .metrics import METRICS, improvement
from .statistics import percentile_interval, recommended_pair_count, sign_test_one_sided
from .types import AuditItem, JsonObject, RunRecord

MIN_COMPLETE_PAIRS = 5


def _audit_item(item: AuditItem) -> JsonObject:
    return {
        "id": item.id,
        "severity": item.severity,
        "message": item.message,
        "evidence": list(item.evidence),
    }


def _pair_runs(
    runs: list[RunRecord], baseline: str, candidate: str, primary_metric: str
) -> tuple[list[tuple[RunRecord, RunRecord]], list[JsonObject], list[AuditItem]]:
    audit: list[AuditItem] = []
    excluded: list[JsonObject] = []
    valid: list[RunRecord] = []
    seen_hashes: dict[str, Path] = {}
    for run in runs:
        if run.condition not in {baseline, candidate}:
            audit.append(
                AuditItem(
                    "UNKNOWN_CONDITION",
                    "error",
                    f"Run uses an undeclared condition: {run.condition or '(empty)'}",
                    (str(run.report_path),),
                )
            )
            continue
        if not run.block:
            audit.append(AuditItem("MISSING_BLOCK", "error", "Every run needs a pairing block"))
            continue
        previous = seen_hashes.get(run.source_hash)
        if previous is not None:
            audit.append(
                AuditItem(
                    "DUPLICATE_SOURCE",
                    "error",
                    "The same source bag appears more than once",
                    (str(previous), str(run.report_path), run.source_hash),
                )
            )
            continue
        seen_hashes[run.source_hash] = run.report_path
        value = run.metrics.get(primary_metric)
        if run.error_finding_ids:
            excluded.append(
                {
                    "report": str(run.report_path),
                    "reason": "StrideLIO error findings",
                    "finding_ids": list(run.error_finding_ids),
                }
            )
            continue
        if value is None:
            excluded.append(
                {"report": str(run.report_path), "reason": f"Missing primary metric {primary_metric}"}
            )
            continue
        valid.append(run)
    grouped: dict[str, dict[str, list[RunRecord]]] = defaultdict(lambda: defaultdict(list))
    for run in valid:
        grouped[run.block][run.condition].append(run)
    pairs: list[tuple[RunRecord, RunRecord]] = []
    for block, conditions in sorted(grouped.items()):
        base_runs = conditions.get(baseline, [])
        candidate_runs = conditions.get(candidate, [])
        if len(base_runs) == 1 and len(candidate_runs) == 1:
            pairs.append((base_runs[0], candidate_runs[0]))
        else:
            audit.append(
                AuditItem(
                    "INCOMPLETE_OR_AMBIGUOUS_BLOCK",
                    "warning",
                    f"Block {block} needs exactly one run from each condition",
                    (f"{baseline}: {len(base_runs)}", f"{candidate}: {len(candidate_runs)}"),
                )
            )
    if len(pairs) < MIN_COMPLETE_PAIRS:
        audit.append(
            AuditItem(
                "TOO_FEW_COMPLETE_PAIRS",
                "warning",
                f"At least {MIN_COMPLETE_PAIRS} complete A/B blocks are required",
                (f"complete blocks: {len(pairs)}",),
            )
        )
    return pairs, excluded, audit


def _design_audit(pairs: list[tuple[RunRecord, RunRecord]]) -> list[AuditItem]:
    if not pairs:
        return []
    audit: list[AuditItem] = []
    scene_mismatches = [base.block for base, candidate in pairs if base.scene != candidate.scene]
    if scene_mismatches:
        audit.append(
            AuditItem(
                "SCENE_MISMATCH",
                "error",
                "Paired runs were recorded under different scene labels",
                tuple(scene_mismatches),
            )
        )
    if any(not base.scene or not candidate.scene for base, candidate in pairs):
        audit.append(
            AuditItem(
                "SCENE_NOT_RECORDED",
                "warning",
                "One or more pairs have no scene label, so scene equivalence cannot be checked",
            )
        )
    order_directions: list[int] = []
    missing_order = False
    for base, candidate in pairs:
        if base.order is None or candidate.order is None:
            missing_order = True
        elif base.order < candidate.order:
            order_directions.append(1)
        elif candidate.order < base.order:
            order_directions.append(-1)
        else:
            audit.append(
                AuditItem(
                    "DUPLICATE_ORDER",
                    "warning",
                    f"Block {base.block} gives both runs the same order",
                )
            )
    if missing_order:
        audit.append(
            AuditItem(
                "ORDER_NOT_RECORDED",
                "warning",
                "Run order is missing, so warming, battery, and time drift cannot be audited",
            )
        )
    elif order_directions and abs(sum(order_directions)) == len(order_directions):
        audit.append(
            AuditItem(
                "ORDER_CONFOUNDED",
                "warning",
                "One condition was always recorded after the other",
                ("Alternate or randomize A/B order in the next experiment",),
            )
        )
    profiles = {run.profile for pair in pairs for run in pair}
    if len(profiles) > 1:
        audit.append(
            AuditItem(
                "PROFILE_MISMATCH",
                "error",
                "StrideLIO profiles differ across compared runs",
                tuple(profiles),
            )
        )
    topics = {run.topic_signature for pair in pairs for run in pair}
    if len(topics) > 1:
        audit.append(
            AuditItem(
                "TOPIC_SELECTION_MISMATCH",
                "error",
                "Compared reports do not use the same topic or TF selection",
            )
        )
    versions = {run.tool_version for pair in pairs for run in pair}
    if len(versions) > 1:
        audit.append(
            AuditItem(
                "TOOL_VERSION_MISMATCH",
                "warning",
                "StrideLIO versions differ across compared runs",
                tuple(sorted(versions)),
            )
        )
    duration_ratios = [
        max(base.duration_s, candidate.duration_s) / max(min(base.duration_s, candidate.duration_s), 1e-9)
        for base, candidate in pairs
    ]
    if duration_ratios and float(np.median(duration_ratios)) > 1.25:
        audit.append(
            AuditItem(
                "DURATION_IMBALANCE",
                "warning",
                "Typical paired recording durations differ by more than 25 percent",
                (f"median longer/shorter ratio: {float(np.median(duration_ratios)):.2f}",),
            )
        )
    return audit


def _metric_summary(
    pairs: list[tuple[RunRecord, RunRecord]], metric_key: str, minimum_effect: float | None = None
) -> JsonObject:
    spec = METRICS[metric_key]
    usable = [
        (base, candidate)
        for base, candidate in pairs
        if base.metrics.get(metric_key) is not None and candidate.metrics.get(metric_key) is not None
    ]
    if not usable:
        return {"available": False, "reason": "No complete pair contains this metric"}
    baseline_values = np.asarray(
        [float(cast(float, base.metrics[metric_key])) for base, _ in usable]
    )
    candidate_values = np.asarray(
        [float(cast(float, candidate.metrics[metric_key])) for _, candidate in usable]
    )
    effects = np.asarray(
        [
            improvement(base, candidate, spec.direction)
            for base, candidate in zip(baseline_values, candidate_values, strict=True)
        ]
    )
    median_effect = float(np.median(effects))
    denominator = max(abs(float(np.median(baseline_values))), 1e-12)
    low, high = percentile_interval(effects)
    return {
        "available": True,
        "metric": metric_key,
        "label": spec.label,
        "unit": spec.unit,
        "direction": spec.direction,
        "pair_count": len(usable),
        "baseline_median": float(np.median(baseline_values)),
        "candidate_median": float(np.median(candidate_values)),
        "median_improvement": median_effect,
        "relative_improvement_percent": 100.0 * median_effect / denominator,
        "bootstrap_median_ci95": [low, high],
        "improved_pair_fraction": float(np.mean(effects > 0)),
        "regressed_pair_fraction": float(np.mean(effects < 0)),
        "sign_test_improvement_p": sign_test_one_sided(effects, positive=True),
        "sign_test_regression_p": sign_test_one_sided(effects, positive=False),
        "minimum_practical_effect": minimum_effect,
        "pair_effects": [
            {
                "block": base.block,
                "scene": base.scene,
                "baseline": float(cast(float, base.metrics[metric_key])),
                "candidate": float(cast(float, candidate.metrics[metric_key])),
                "improvement": float(effect),
            }
            for (base, candidate), effect in zip(usable, effects, strict=True)
        ],
        "_effect_array": effects,
    }


def _verdict(primary: JsonObject, audit: list[AuditItem], minimum_effect: float) -> JsonObject:
    errors = [item for item in audit if item.severity == "error"]
    warnings = [item for item in audit if item.severity == "warning"]
    if errors:
        return {
            "code": "INVALID_DESIGN",
            "summary": "The comparison is invalid until the design errors are corrected.",
            "evidence_strength": "none",
        }
    if not primary.get("available") or int(primary.get("pair_count", 0)) < MIN_COMPLETE_PAIRS:
        return {
            "code": "INSUFFICIENT_EVIDENCE",
            "summary": "There are not enough valid paired runs to judge the change.",
            "evidence_strength": "low",
        }
    effect = float(primary["median_improvement"])
    low, high = [float(value) for value in primary["bootstrap_median_ci95"]]
    consistency = float(primary["improved_pair_fraction"])
    improvement_p = float(primary["sign_test_improvement_p"])
    regression_p = float(primary["sign_test_regression_p"])
    supported_improvement = (
        effect >= minimum_effect and low > 0 and consistency >= 0.8 and improvement_p < 0.05
    )
    supported_regression = (
        effect <= -minimum_effect
        and high < 0
        and float(primary["regressed_pair_fraction"]) >= 0.8
        and regression_p < 0.05
    )
    confounding_ids = {
        "ORDER_CONFOUNDED",
        "ORDER_NOT_RECORDED",
        "DURATION_IMBALANCE",
        "TOOL_VERSION_MISMATCH",
        "SCENE_NOT_RECORDED",
    }
    confounded = any(item.id in confounding_ids for item in warnings)
    if supported_improvement and not confounded:
        return {
            "code": "SUPPORTED_IMPROVEMENT",
            "summary": "The candidate shows a repeatable improvement above the declared practical threshold.",
            "evidence_strength": "moderate",
        }
    if supported_improvement:
        return {
            "code": "PROMISING_BUT_CONFOUNDED",
            "summary": (
                "The candidate looks better, but the experiment design still offers a competing explanation."
            ),
            "evidence_strength": "low",
        }
    if supported_regression:
        return {
            "code": "SUPPORTED_REGRESSION",
            "summary": "The candidate shows a repeatable regression above the declared practical threshold.",
            "evidence_strength": "moderate",
        }
    if effect >= minimum_effect and consistency >= 0.6:
        return {
            "code": "PROMISING",
            "summary": "The candidate may be better, but the current runs do not support a firm decision.",
            "evidence_strength": "low",
        }
    return {
        "code": "INCONCLUSIVE",
        "summary": "The observed difference is too small, inconsistent, or uncertain for a decision.",
        "evidence_strength": "low",
    }


def analyze_manifest(path: Path) -> JsonObject:
    manifest, runs = load_manifest(path)
    experiment = manifest["experiment"]
    baseline = str(experiment["baseline"])
    candidate = str(experiment["candidate"])
    primary_metric = str(experiment["primary_metric"])
    minimum_effect = float(experiment["minimum_practical_effect"])
    pairs, excluded, audit = _pair_runs(runs, baseline, candidate, primary_metric)
    audit.extend(_design_audit(pairs))
    primary = _metric_summary(pairs, primary_metric, minimum_effect)
    effects = primary.pop("_effect_array", np.array([], dtype=float))
    verdict = _verdict(primary, audit, minimum_effect)
    recommended = recommended_pair_count(effects, minimum_effect)
    secondary: list[JsonObject] = []
    for metric_key in METRICS:
        if metric_key == primary_metric:
            continue
        summary = _metric_summary(pairs, metric_key)
        summary.pop("_effect_array", None)
        if summary.get("available"):
            secondary.append(summary)
    completed = int(primary.get("pair_count", 0))
    return {
        "schema_version": "1.0",
        "tool": {"name": "StrideTrial", "version": "0.1.0"},
        "created_at": datetime.now(timezone.utc).isoformat(),
        "manifest": {"path": str(path.resolve()), "sha256": canonical_hash(manifest)},
        "experiment": {
            "name": str(experiment.get("name", path.stem)),
            "baseline": baseline,
            "candidate": candidate,
            "primary_metric": primary_metric,
            "minimum_practical_effect": minimum_effect,
            "declared_design": str(experiment.get("design", "unspecified")),
        },
        "design_audit": {
            "status": "error" if any(item.severity == "error" for item in audit) else "reviewed",
            "items": [_audit_item(item) for item in audit],
        },
        "included_pair_count": len(pairs),
        "excluded_runs": excluded,
        "primary_analysis": primary,
        "secondary_metrics": secondary,
        "verdict": verdict,
        "next_experiment": {
            "heuristic_recommended_total_pairs": recommended,
            "additional_pairs": max(0, recommended - completed),
            "note": (
                "This is a variability-based planning heuristic, "
                "not a guaranteed statistical power calculation."
            ),
        },
        "safety_notice": (
            "Offline experiment evidence only. This result does not authorize motion, certify safety, "
            "or prove a physical cause."
        ),
    }
