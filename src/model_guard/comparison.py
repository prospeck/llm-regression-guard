from __future__ import annotations

from model_guard.models import CaseFlip, Category, ComparisonReport, RunStatus, RunSummary


def compare_runs(
    baseline: RunSummary | None,
    candidate: RunSummary,
    *,
    warning_threshold: float,
    critical_threshold: float,
) -> ComparisonReport:
    categories: tuple[Category, ...] = ("billing", "technical", "account", "general")
    if baseline is None:
        return ComparisonReport(
            baseline_run_id=None,
            candidate_run_id=candidate.run_id,
            status="pass",
            pass_rate_delta=0.0,
            baseline_pass_rate=None,
            candidate_pass_rate=candidate.pass_rate,
            per_category_delta={category: 0.0 for category in categories},
            regressions=[],
            improvements=[],
            warning_threshold=warning_threshold,
            critical_threshold=critical_threshold,
        )

    baseline_by_id = {result.case_id: result for result in baseline.results}
    candidate_by_id = {result.case_id: result for result in candidate.results}
    regressions: list[CaseFlip] = []
    improvements: list[CaseFlip] = []
    for case_id in sorted(set(baseline_by_id) & set(candidate_by_id)):
        old, new = baseline_by_id[case_id], candidate_by_id[case_id]
        flip = CaseFlip(
            case_id=case_id,
            category=new.category,
            old_output=old.actual,
            new_output=new.actual,
            old_summary_score=old.summary_score,
            new_summary_score=new.summary_score,
        )
        if old.passed and not new.passed:
            regressions.append(flip)
        elif not old.passed and new.passed:
            improvements.append(flip)

    delta = candidate.pass_rate - baseline.pass_rate
    status: RunStatus = "pass"
    if delta <= -critical_threshold:
        status = "critical"
    elif delta <= -warning_threshold:
        status = "warning"
    return ComparisonReport(
        baseline_run_id=baseline.run_id,
        candidate_run_id=candidate.run_id,
        status=status,
        pass_rate_delta=delta,
        baseline_pass_rate=baseline.pass_rate,
        candidate_pass_rate=candidate.pass_rate,
        per_category_delta={
            category: candidate.category_accuracy.get(category, 0.0)
            - baseline.category_accuracy.get(category, 0.0)
            for category in categories
        },
        regressions=regressions,
        improvements=improvements,
        warning_threshold=warning_threshold,
        critical_threshold=critical_threshold,
    )
