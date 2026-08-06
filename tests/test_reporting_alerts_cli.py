from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from model_guard.alerts import send_slack_alert
from model_guard.classifier import SupportEmailClassifier
from model_guard.cli import run_evaluation
from model_guard.comparison import compare_runs
from model_guard.judges import LexicalSummaryJudge
from model_guard.providers import RuleBasedProvider
from model_guard.reporting import generate_report, markdown_summary
from model_guard.runner import EvaluationRunner


async def build_run(dataset, prompt):
    runner = EvaluationRunner(
        SupportEmailClassifier(RuleBasedProvider(), prompt),
        LexicalSummaryJudge(),
        concurrency=4,
        summary_pass_score=3,
    )
    return await runner.run(dataset)


@pytest.mark.asyncio
async def test_html_report_is_self_contained(dataset, baseline_prompt, tmp_path: Path) -> None:
    run = await build_run(dataset, baseline_prompt)
    comparison = compare_runs(None, run, warning_threshold=0.03, critical_threshold=0.08)
    report = generate_report(run, comparison, [run], tmp_path)
    html = report.read_text(encoding="utf-8")
    assert "Model Regression Report" in html
    assert run.run_id in html
    assert (tmp_path / "latest.html").exists()
    assert "Pass rate" in markdown_summary(run, comparison, report)


@pytest.mark.asyncio
async def test_missing_slack_webhook_is_safe(dataset, baseline_prompt) -> None:
    run = await build_run(dataset, baseline_prompt)
    comparison = compare_runs(None, run, warning_threshold=0.03, critical_threshold=0.08)
    result = await send_slack_alert(None, run, comparison, None)
    assert result.sent is False
    assert "not configured" in result.reason


@pytest.mark.asyncio
async def test_cli_runs_end_to_end(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MRG_DATABASE_PATH", str(tmp_path / "runs.db"))
    monkeypatch.setenv("MRG_REPORT_DIR", str(tmp_path / "reports"))
    args = argparse.Namespace(
        prompt=Path("prompts/v1.yaml"),
        dataset=Path("data/golden_dataset_v1.json"),
        provider="rules",
        model="deterministic-rules-v1",
        judge="lexical",
        baseline=None,
        fail_on_critical=True,
    )
    assert await run_evaluation(args) == 0
    assert (tmp_path / "reports" / "latest.html").exists()
    assert (tmp_path / "reports" / "latest-summary.md").exists()
