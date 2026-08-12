"""Generate a deterministic, reviewable synthetic StrideTrial example."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .analysis import analyze_manifest
from .report import write_report


def _source_hash(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _stridelio_report(label: str, rmse: float, *, candidate: bool) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "tool": {"name": "StrideLIO", "version": "0.1.1"},
        "source": {"path": f"synthetic/{label}.db3", "sha256": _source_hash(label), "duration_s": 30.0},
        "profile": "unitree-l2",
        "topic_selection": {
            "cloud_topic": "/unilidar/cloud",
            "imu_topic": "/unilidar/imu",
            "pose_topic": "/Odometry",
            "tf_parent": "camera_init",
            "tf_child": "body",
        },
        "cycle_proxy": {"frequency_hz": 2.0, "confidence": 0.91},
        "spectral": {"structural_ratio": 0.12 if candidate else 0.18},
        "synchronization": {"offset_s": 0.009 if candidate else 0.018},
        "icp": {
            "rmse_median_m": rmse,
            "rmse_p95_m": rmse * 1.75,
            "fitness_median": 0.86 if candidate else 0.75,
        },
        "pose": {"jump_count": 0 if candidate else 1},
        "model": {"status": "not_fitted"},
        "findings": [],
        "safety_notice": "Synthetic demonstration only.",
    }


def create_demo(output_dir: Path) -> tuple[Path, Path, Path]:
    data_dir = output_dir / "inputs"
    data_dir.mkdir(parents=True, exist_ok=True)
    baseline_values = [0.032, 0.030, 0.031, 0.034, 0.029, 0.033]
    candidate_values = [0.024, 0.023, 0.024, 0.025, 0.022, 0.025]
    runs: list[dict[str, object]] = []
    for index, (baseline_value, candidate_value) in enumerate(
        zip(baseline_values, candidate_values, strict=True), start=1
    ):
        block = f"pair-{index:02d}"
        first_condition = "candidate" if index % 2 == 0 else "baseline"
        entries = [
            ("baseline", baseline_value, first_condition == "baseline"),
            ("candidate", candidate_value, first_condition == "candidate"),
        ]
        for condition, value, is_first in entries:
            label = f"{block}-{condition}"
            report_path = data_dir / f"{label}.json"
            report_path.write_text(
                json.dumps(
                    _stridelio_report(label, value, candidate=condition == "candidate"),
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            runs.append(
                {
                    "condition": condition,
                    "block": block,
                    "scene": "indoor-corridor-a",
                    "order": 1 if is_first else 2,
                    "report": str(report_path.relative_to(output_dir)),
                }
            )
    manifest = {
        "schema_version": "1.0",
        "experiment": {
            "name": "合成示例　减振安装 A/B 复测",
            "baseline": "baseline",
            "candidate": "candidate",
            "primary_metric": "icp_rmse_median_m",
            "minimum_practical_effect": 0.004,
            "design": "blocked-paired-alternating-order",
        },
        "runs": runs,
    }
    manifest_path = output_dir / "experiment.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    payload = analyze_manifest(manifest_path)
    json_path, html_path = write_report(payload, output_dir)
    return manifest_path, json_path, html_path
