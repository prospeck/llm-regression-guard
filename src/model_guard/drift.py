from __future__ import annotations

from model_guard.models import ComparisonReport, RunSummary


def apply_slow_drift_detection(
    comparison: ComparisonReport,
    history: list[RunSummary],
    *,
    window: int,
    minimum_pass_rate: float,
) -> ComparisonReport:
    ordered = sorted(history, key=lambda run: run.created_at)
    recent = ordered[-window:]
    if len(recent) < window:
        return comparison
    average = sum(run.pass_rate for run in recent) / window
    slow_drift = average < minimum_pass_rate
    status = comparison.status
    if slow_drift and status == "pass":
        status = "warning"
    return comparison.model_copy(
        update={
            "status": status,
            "slow_drift_detected": slow_drift,
            "rolling_average": average,
        }
    )
