from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from model_guard.classifier import SupportEmailClassifier
from model_guard.comparison import compare_runs
from model_guard.drift import apply_slow_drift_detection
from model_guard.judges import LexicalSummaryJudge
from model_guard.models import RunSummary
from model_guard.providers import RuleBasedProvider
from model_guard.runner import EvaluationRunner
from model_guard.storage import RunStore


async def evaluate(dataset, prompt) -> RunSummary:
    runner = EvaluationRunner(
        SupportEmailClassifier(RuleBasedProvider(), prompt),
        LexicalSummaryJudge(),
        concurrency=8,
        summary_pass_score=2,
    )
    return await runner.run(dataset)


@pytest.mark.asyncio
async def test_runner_collects_every_dimension(dataset, baseline_prompt) -> None:
    run = await evaluate(dataset, baseline_prompt)
    assert run.total_cases == 52
    assert len(run.results) == 52
    assert 0 <= run.pass_rate <= 1
    assert set(run.category_accuracy) == {"billing", "technical", "account", "general"}
    assert run.total_input_tokens > 0
    assert all(result.latency_ms >= 0 for result in run.results)


@pytest.mark.asyncio
async def test_candidate_detects_regressions(dataset, baseline_prompt, candidate_prompt) -> None:
    baseline = await evaluate(dataset, baseline_prompt)
    candidate = await evaluate(dataset, candidate_prompt)
    comparison = compare_runs(baseline, candidate, warning_threshold=0.03, critical_threshold=0.08)
    assert comparison.pass_rate_delta < 0
    assert comparison.status in {"warning", "critical"}
    assert comparison.regressions
    assert "billing-010" in {item.case_id for item in comparison.regressions}


@pytest.mark.asyncio
async def test_sqlite_round_trip(dataset, baseline_prompt, tmp_path: Path) -> None:
    run = await evaluate(dataset, baseline_prompt)
    store = RunStore(tmp_path / "runs.db")
    store.save(run)
    assert store.get(run.run_id) == run
    assert store.latest() == run
    assert store.list(limit=1) == [run]
    assert store.get("missing") is None


@pytest.mark.asyncio
async def test_first_run_has_no_regressions(dataset, baseline_prompt) -> None:
    run = await evaluate(dataset, baseline_prompt)
    comparison = compare_runs(None, run, warning_threshold=0.03, critical_threshold=0.08)
    assert comparison.status == "pass"
    assert comparison.baseline_run_id is None


def test_slow_drift_requires_complete_window(dataset, baseline_prompt) -> None:
    del dataset, baseline_prompt
    base = RunSummary(
        run_id="run0",
        prompt_version="v1",
        prompt_path="p",
        dataset_version="d",
        provider="rules",
        model="rules",
        total_cases=10,
        passed_cases=8,
        pass_rate=0.8,
        category_accuracy={"billing": 0.8, "technical": 0.8, "account": 0.8, "general": 0.8},
        mean_summary_score=4,
        mean_latency_ms=1,
        total_input_tokens=1,
        total_output_tokens=1,
        results=[],
    )
    comparison = compare_runs(None, base, warning_threshold=0.03, critical_threshold=0.08)
    incomplete = apply_slow_drift_detection(
        comparison, [base] * 3, window=7, minimum_pass_rate=0.85
    )
    assert incomplete.slow_drift_detected is False
    history = [
        base.model_copy(
            update={"run_id": f"run{i}", "created_at": datetime.now(UTC) + timedelta(minutes=i)}
        )
        for i in range(7)
    ]
    drift = apply_slow_drift_detection(comparison, history, window=7, minimum_pass_rate=0.85)
    assert drift.slow_drift_detected is True
    assert drift.status == "warning"
