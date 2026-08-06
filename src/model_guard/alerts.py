from __future__ import annotations

import httpx

from model_guard.models import AlertResult, ComparisonReport, RunSummary


async def send_slack_alert(
    webhook_url: str | None,
    run: RunSummary,
    comparison: ComparisonReport,
    report_url: str | None,
) -> AlertResult:
    if not webhook_url:
        return AlertResult(sent=False, reason="MRG_SLACK_WEBHOOK_URL is not configured")
    headline = (
        f"{comparison.status.upper()}: {len(comparison.regressions)} regressions; "
        f"pass rate {run.pass_rate:.1%} ({comparison.pass_rate_delta:+.1%})"
    )
    fields = [
        {"type": "mrkdwn", "text": f"*Prompt*\n{run.prompt_version}"},
        {"type": "mrkdwn", "text": f"*Model*\n{run.provider}/{run.model}"},
        {"type": "mrkdwn", "text": f"*Summary score*\n{run.mean_summary_score:.2f}/5"},
        {"type": "mrkdwn", "text": f"*Slow drift*\n{comparison.slow_drift_detected}"},
    ]
    blocks: list[dict[str, object]] = [
        {"type": "header", "text": {"type": "plain_text", "text": "Model Regression Guard"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": headline}},
        {"type": "section", "fields": fields},
    ]
    if report_url:
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Open report"},
                        "url": report_url,
                    }
                ],
            }
        )
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(webhook_url, json={"text": headline, "blocks": blocks})
    response.raise_for_status()
    return AlertResult(sent=True, reason="Slack webhook accepted the alert")
