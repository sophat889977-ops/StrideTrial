from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from stridetrial.analysis import analyze_manifest
from stridetrial.metrics import improvement


def _report(label: str, rmse: float, *, error: bool = False) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "tool": {"name": "StrideLIO", "version": "0.1.1"},
        "source": {"sha256": label, "duration_s": 30.0},
        "profile": "unitree-l2",
        "topic_selection": {"cloud_topic": "/cloud", "imu_topic": "/imu"},
        "spectral": {"structural_ratio": 0.1},
        "synchronization": {"offset_s": 0.01},
        "icp": {"rmse_median_m": rmse, "rmse_p95_m": rmse * 2, "fitness_median": 0.8},
        "pose": {"jump_count": 0},
        "findings": [{"id": "BAD_INPUT", "severity": "error"}] if error else [],
    }


def _manifest(
    tmp_path: Path,
    baseline: list[float],
    candidate: list[float],
    *,
    order_confounded: bool = False,
    duplicate_source: bool = False,
    candidate_scene: str = "corridor",
) -> Path:
    runs: list[dict[str, object]] = []
    for index, (base_value, candidate_value) in enumerate(
        zip(baseline, candidate, strict=True), start=1
    ):
        for condition, value in (("base", base_value), ("candidate", candidate_value)):
            label = f"{condition}-{index}"
            report = _report(label, value)
            if duplicate_source and index == len(baseline) and condition == "candidate":
                report["source"]["sha256"] = "base-1"
            report_path = tmp_path / f"{label}.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            if order_confounded:
                order = 1 if condition == "base" else 2
            else:
                base_first = index % 2 == 1
                order = 1 if (condition == "base") == base_first else 2
            runs.append(
                {
                    "condition": condition,
                    "block": f"pair-{index}",
                    "scene": candidate_scene if condition == "candidate" else "corridor",
                    "order": order,
                    "report": report_path.name,
                }
            )
    payload = {
        "schema_version": "1.0",
        "experiment": {
            "name": "test",
            "baseline": "base",
            "candidate": "candidate",
            "primary_metric": "icp_rmse_median_m",
            "minimum_practical_effect": 0.004,
        },
        "runs": runs,
    }
    path = tmp_path / "experiment.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_supported_improvement_for_balanced_repeated_pairs(tmp_path: Path) -> None:
    path = _manifest(
        tmp_path,
        [0.032, 0.030, 0.031, 0.034, 0.029, 0.033],
        [0.024, 0.023, 0.024, 0.025, 0.022, 0.025],
    )
    result = analyze_manifest(path)
    assert result["verdict"]["code"] == "SUPPORTED_IMPROVEMENT"
    assert result["primary_analysis"]["improved_pair_fraction"] == 1.0
    assert result["primary_analysis"]["sign_test_improvement_p"] == pytest.approx(0.015625)


def test_fixed_ab_order_downgrades_an_apparent_improvement(tmp_path: Path) -> None:
    path = _manifest(
        tmp_path,
        [0.032, 0.030, 0.031, 0.034, 0.029, 0.033],
        [0.024, 0.023, 0.024, 0.025, 0.022, 0.025],
        order_confounded=True,
    )
    result = analyze_manifest(path)
    assert result["verdict"]["code"] == "PROMISING_BUT_CONFOUNDED"
    assert "ORDER_CONFOUNDED" in {item["id"] for item in result["design_audit"]["items"]}


def test_duplicate_source_invalidates_the_design(tmp_path: Path) -> None:
    path = _manifest(
        tmp_path,
        [0.032, 0.030, 0.031, 0.034, 0.029, 0.033],
        [0.024, 0.023, 0.024, 0.025, 0.022, 0.025],
        duplicate_source=True,
    )
    result = analyze_manifest(path)
    assert result["verdict"]["code"] == "INVALID_DESIGN"
    assert "DUPLICATE_SOURCE" in {item["id"] for item in result["design_audit"]["items"]}


def test_scene_mismatch_invalidates_the_design(tmp_path: Path) -> None:
    path = _manifest(
        tmp_path,
        [0.032, 0.030, 0.031, 0.034, 0.029],
        [0.024, 0.023, 0.024, 0.025, 0.022],
        candidate_scene="slope",
    )
    result = analyze_manifest(path)
    assert result["verdict"]["code"] == "INVALID_DESIGN"
    assert "SCENE_MISMATCH" in {item["id"] for item in result["design_audit"]["items"]}


def test_fewer_than_five_pairs_is_insufficient(tmp_path: Path) -> None:
    path = _manifest(tmp_path, [0.032] * 4, [0.024] * 4)
    result = analyze_manifest(path)
    assert result["verdict"]["code"] == "INSUFFICIENT_EVIDENCE"


def test_consistent_regression_is_reported(tmp_path: Path) -> None:
    path = _manifest(tmp_path, [0.020] * 6, [0.030] * 6)
    result = analyze_manifest(path)
    assert result["verdict"]["code"] == "SUPPORTED_REGRESSION"


def test_improvement_direction_handles_lower_and_higher_metrics() -> None:
    assert improvement(0.03, 0.02, "lower") == pytest.approx(0.01)
    assert improvement(0.70, 0.85, "higher") == pytest.approx(0.15)


def test_report_with_error_finding_is_excluded(tmp_path: Path) -> None:
    path = _manifest(
        tmp_path,
        [0.032, 0.030, 0.031, 0.034, 0.029, 0.033],
        [0.024, 0.023, 0.024, 0.025, 0.022, 0.025],
    )
    report_path = tmp_path / "candidate-6.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["findings"] = [{"id": "ICP_FAILED", "severity": "error"}]
    report_path.write_text(json.dumps(report), encoding="utf-8")
    result = analyze_manifest(path)
    assert result["included_pair_count"] == 5
    assert result["excluded_runs"][0]["finding_ids"] == ["ICP_FAILED"]
