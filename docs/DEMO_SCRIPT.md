# Three-minute portfolio walkthrough

## 0:00-0:30 - State the problem

“Prompt changes are code changes without compiler guarantees. This system evaluates every
candidate against stable behavior before merge and shows exactly which user cases regressed.”

## 0:30-1:00 - Show inputs

Open `prompts/v1.yaml`, `prompts/v2_candidate.yaml`, and one case in
`data/golden_dataset_v1.json`. Point out stable IDs, expected category and summary,
difficulty, tags, notes, and review status.

## 1:00-1:30 - Run the demo

```powershell
uv run python scripts/demo_runs.py
```

Explain that the first run establishes the baseline and the second uses the exact same
dataset. Show the 80.8% to 71.2% drop and critical result.

## 1:30-2:15 - Show evidence

Open `reports/latest.html` or the dashboard at <http://localhost:8502>. Show the scorecards,
category bars, pass-to-fail cases, old/new structured output, and trend. Emphasize that a
reviewer gets failure examples, not only an aggregate red light.

## 2:15-2:45 - Show CI

Open `.github/workflows/prompt-regression.yml`. Explain the path trigger, deterministic free
baseline, candidate run, artifact upload, idempotent PR comment, and final blocking step.

## 2:45-3:00 - Close honestly

“The included mode proves the pipeline without paid credentials. I also implemented Ollama
and OpenAI adapters behind the same typed port. The seed labels remain marked for human
review; in production, label ownership is part of the quality system.”

