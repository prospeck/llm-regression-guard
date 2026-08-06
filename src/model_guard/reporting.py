from __future__ import annotations

import json
import shutil
from pathlib import Path

from jinja2 import Environment, select_autoescape

from model_guard.models import ComparisonReport, RunSummary

TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Model Regression Report {{ run.run_id }}</title>
<style>
:root{--bg:#0b1020;--card:#151c32;--ink:#edf2ff;--muted:#9faccc;--green:#3ddc97;--red:#ff647c;--yellow:#f7c948;--line:#2a3658}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:32px}h1,h2{margin-top:0}.muted{color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;margin:22px 0}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}.value{font-size:30px;font-weight:750}.pass{color:var(--green)}.warning{color:var(--yellow)}.critical{color:var(--red)}
table{width:100%;border-collapse:collapse;background:var(--card);border-radius:14px;overflow:hidden}th,td{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid var(--line)}th{color:var(--muted)}pre{white-space:pre-wrap;margin:0;font:13px system-ui}.bar{height:10px;background:#25304f;border-radius:8px}.bar span{display:block;height:100%;background:var(--green);border-radius:8px}
</style></head><body><main>
<p class="muted">MODEL REGRESSION GUARD / RUN {{ run.run_id }}</p><h1 class="{{ comparison.status }}">{{ comparison.status|upper }}</h1>
<p>Prompt <strong>{{ run.prompt_version }}</strong> · {{ run.provider }}/{{ run.model }} · Dataset {{ run.dataset_version }} · {{ run.created_at }}</p>
<section class="grid"><div class="card"><div class="muted">Pass rate</div><div class="value">{{ pct(run.pass_rate) }}</div></div>
<div class="card"><div class="muted">Delta</div><div class="value {{ comparison.status }}">{{ signed_pct(comparison.pass_rate_delta) }}</div></div>
<div class="card"><div class="muted">Regressions</div><div class="value">{{ comparison.regressions|length }}</div></div>
<div class="card"><div class="muted">Mean summary</div><div class="value">{{ '%.2f'|format(run.mean_summary_score) }}/5</div></div>
<div class="card"><div class="muted">Mean latency</div><div class="value">{{ '%.0f'|format(run.mean_latency_ms) }}ms</div></div></section>
<h2>Per-category accuracy</h2><section class="grid">{% for category, value in run.category_accuracy.items() %}<div class="card"><strong>{{ category|title }}</strong><p>{{ pct(value) }} ({{ signed_pct(comparison.per_category_delta[category]) }})</p><div class="bar"><span style="width:{{ value * 100 }}%"></span></div></div>{% endfor %}</section>
<h2>Regressed cases</h2>{% if comparison.regressions %}<table><thead><tr><th>Case</th><th>Old output</th><th>New output</th></tr></thead><tbody>{% for item in comparison.regressions %}<tr><td><strong>{{ item.case_id }}</strong><br>{{ item.category }}</td><td><pre>{{ pretty(item.old_output) }}</pre></td><td><pre>{{ pretty(item.new_output) }}</pre></td></tr>{% endfor %}</tbody></table>{% else %}<div class="card">No pass-to-fail flips.</div>{% endif %}
<h2>Run trend</h2><div class="card"><svg viewBox="0 0 700 180" role="img" aria-label="Pass rate trend"><polyline fill="none" stroke="#3ddc97" stroke-width="4" points="{{ trend_points }}"/>{% for point in trend %}<circle cx="{{ point.x }}" cy="{{ point.y }}" r="5" fill="#edf2ff"><title>{{ point.label }}</title></circle>{% endfor %}</svg></div>
<details><summary>All case results</summary><table><thead><tr><th>ID</th><th>Expected</th><th>Actual</th><th>Summary</th><th>Latency</th></tr></thead><tbody>{% for item in run.results %}<tr><td>{{ item.case_id }}</td><td>{{ item.expected.category }}</td><td>{{ item.actual.category if item.actual else item.error }}</td><td>{{ '%.2f'|format(item.summary_score) }}</td><td>{{ '%.0f'|format(item.latency_ms) }}ms</td></tr>{% endfor %}</tbody></table></details>
</main></body></html>"""


def _trend(history: list[RunSummary]) -> tuple[list[dict[str, object]], str]:
    ordered = sorted(history, key=lambda item: item.created_at)[-20:]
    if not ordered:
        return [], ""
    denominator = max(1, len(ordered) - 1)
    points = [
        {
            "x": 30 + index * 640 / denominator,
            "y": 160 - run.pass_rate * 130,
            "label": f"{run.prompt_version}: {run.pass_rate:.1%}",
        }
        for index, run in enumerate(ordered)
    ]
    return points, " ".join(f"{point['x']},{point['y']}" for point in points)


def generate_report(
    run: RunSummary,
    comparison: ComparisonReport,
    history: list[RunSummary],
    report_dir: Path,
) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    trend, trend_points = _trend(history)
    environment = Environment(autoescape=select_autoescape(["html"]))
    template = environment.from_string(TEMPLATE)
    html = template.render(
        run=run,
        comparison=comparison,
        trend=trend,
        trend_points=trend_points,
        pct=lambda value: f"{value:.1%}",
        signed_pct=lambda value: f"{value:+.1%}",
        pretty=lambda value: json.dumps(value.model_dump(mode="json") if value else None, indent=2),
    )
    output = report_dir / f"{run.run_id}.html"
    output.write_text(html, encoding="utf-8")
    shutil.copyfile(output, report_dir / "latest.html")
    return output


def markdown_summary(run: RunSummary, comparison: ComparisonReport, report: Path) -> str:
    return (
        f"## Model Regression Guard: {comparison.status.upper()}\n\n"
        f"- Pass rate: **{run.pass_rate:.1%}** ({comparison.pass_rate_delta:+.1%})\n"
        f"- Regressions: **{len(comparison.regressions)}**\n"
        f"- Improvements: **{len(comparison.improvements)}**\n"
        f"- Prompt: `{run.prompt_version}` on `{run.provider}/{run.model}`\n"
        f"- Report artifact: `{report}`\n"
    )
