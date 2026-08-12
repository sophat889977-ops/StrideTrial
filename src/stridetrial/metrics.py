"""StrideLIO metric extraction and direction handling."""

from __future__ import annotations

from math import isfinite
from typing import Any

from .types import MetricSpec

METRICS: dict[str, MetricSpec] = {
    "icp_rmse_median_m": MetricSpec(
        "icp_rmse_median_m", "Median scan ICP residual", "m", "lower"
    ),
    "icp_rmse_p95_m": MetricSpec("icp_rmse_p95_m", "P95 scan ICP residual", "m", "lower"),
    "icp_fitness_median": MetricSpec("icp_fitness_median", "Median scan ICP fitness", "", "higher"),
    "time_offset_abs_ms": MetricSpec("time_offset_abs_ms", "Absolute IMU time offset", "ms", "lower"),
    "pose_jump_rate_per_min": MetricSpec(
        "pose_jump_rate_per_min", "Pose jump rate", "jumps/min", "lower"
    ),
    "structural_energy_ratio": MetricSpec(
        "structural_energy_ratio", "Structural-band IMU energy ratio", "", "lower"
    ),
}


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if isfinite(result) else None


def extract_metrics(report: dict[str, Any]) -> dict[str, float | None]:
    duration_s = max(_finite(report.get("source", {}).get("duration_s")) or 0.0, 1e-9)
    offset_s = _finite(report.get("synchronization", {}).get("offset_s"))
    jump_count = _finite(report.get("pose", {}).get("jump_count"))
    return {
        "icp_rmse_median_m": _finite(report.get("icp", {}).get("rmse_median_m")),
        "icp_rmse_p95_m": _finite(report.get("icp", {}).get("rmse_p95_m")),
        "icp_fitness_median": _finite(report.get("icp", {}).get("fitness_median")),
        "time_offset_abs_ms": abs(offset_s) * 1000.0 if offset_s is not None else None,
        "pose_jump_rate_per_min": jump_count * 60.0 / duration_s if jump_count is not None else None,
        "structural_energy_ratio": _finite(report.get("spectral", {}).get("structural_ratio")),
    }


def improvement(baseline: float, candidate: float, direction: str) -> float:
    if direction == "lower":
        return baseline - candidate
    return candidate - baseline

