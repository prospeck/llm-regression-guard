from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

import anyio

from model_guard.alerts import send_slack_alert
from model_guard.classifier import SupportEmailClassifier
from model_guard.comparison import compare_runs
from model_guard.config import Settings
from model_guard.dataset import load_dataset
from model_guard.drift import apply_slow_drift_detection
from model_guard.judges import build_judge
from model_guard.prompts import load_prompt
from model_guard.providers import build_provider
from model_guard.reporting import generate_report, markdown_summary
from model_guard.runner import EvaluationRunner
from model_guard.storage import RunStore


async def run_evaluation(args: argparse.Namespace) -> int:
    updates = {
        key: value
        for key, value in {
            "prompt_path": args.prompt,
            "dataset_path": args.dataset,
            "provider": args.provider,
            "model": args.model,
            "judge": args.judge,
        }.items()
        if value is not None
    }
    settings = Settings(**updates)
    settings.ensure_directories()
    prompt = load_prompt(settings.prompt_path)
    dataset = load_dataset(settings.dataset_path)
    provider = build_provider(settings)
    judge = build_judge(settings)
    classifier = SupportEmailClassifier(provider, prompt)
    runner = EvaluationRunner(
        classifier,
        judge,
        concurrency=settings.concurrency,
        summary_pass_score=settings.summary_pass_score,
    )
    store = RunStore(settings.database_path)
    baseline = store.get(args.baseline) if args.baseline else store.latest()
    run = await runner.run(dataset)
    store.save(run)
    comparison = compare_runs(
        baseline,
        run,
        warning_threshold=settings.warning_threshold,
        critical_threshold=settings.critical_threshold,
    )
    history = store.list(limit=max(20, settings.drift_window))
    comparison = apply_slow_drift_detection(
        comparison,
        history,
        window=settings.drift_window,
        minimum_pass_rate=settings.drift_minimum_pass_rate,
    )
    report = generate_report(run, comparison, history, settings.report_dir)
    summary = markdown_summary(run, comparison, report)
    (settings.report_dir / "latest-summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    print(json.dumps(comparison.model_dump(mode="json"), indent=2))
    if github_summary := os.getenv("GITHUB_STEP_SUMMARY"):
        await anyio.Path(github_summary).write_text(summary, encoding="utf-8")
    if comparison.status != "pass" or comparison.slow_drift_detected:
        report_url = (
            f"{settings.report_base_url.rstrip('/')}/{report.name}"
            if settings.report_base_url
            else None
        )
        alert = await send_slack_alert(settings.slack_webhook_url, run, comparison, report_url)
        print(f"Slack: {alert.reason}")
    if args.fail_on_critical and comparison.status == "critical":
        return 2
    return 0


def history() -> int:
    settings = Settings()
    store = RunStore(settings.database_path)
    for run in store.list():
        print(
            f"{run.run_id} {run.created_at.isoformat()} {run.prompt_version} "
            f"{run.provider}/{run.model} pass={run.pass_rate:.1%}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="model-guard")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run", help="Evaluate a prompt and compare it with the latest run")
    run.add_argument("--prompt", type=Path)
    run.add_argument("--dataset", type=Path)
    run.add_argument("--provider", choices=["rules", "ollama", "openai"])
    run.add_argument("--model")
    run.add_argument("--judge", choices=["lexical", "ollama", "openai"])
    run.add_argument("--baseline", help="Explicit baseline run ID; defaults to latest")
    run.add_argument("--fail-on-critical", action="store_true")
    subparsers.add_parser("history", help="List recent runs")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    code = asyncio.run(run_evaluation(args)) if args.command == "run" else history()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
