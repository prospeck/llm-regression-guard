# LLM Regression Guard

LLM Regression Guard is an internal-quality platform that treats prompts and model choices like deployable code. It evaluates a typed customer-support classifier against a versioned golden dataset, stores every result in SQLite, compares candidate runs to a baseline, detects abrupt regressions and seven-run slow drift, generates a self-contained HTML diff report, and can notify Slack or block a pull request before degraded behavior reaches users.

The default path is free and deterministic. Ollama supplies real local-LLM runs; an optional OpenAI Responses API adapter supports `gpt-4o-mini` when credentials are explicitly configured.

## Architecture

```mermaid
flowchart LR
    P["Versioned prompt YAML"] --> R["Async evaluation runner"]
    D["52-case golden JSON"] --> R
    R --> F{"Provider"}
    F -->|free CI| Rules["Deterministic rules"]
    F -->|free local LLM| Ollama["Ollama"]
    F -->|optional| OpenAI["OpenAI Responses API"]
    Rules --> S["Category + summary scores"]
    Ollama --> S
    OpenAI --> S
    S --> DB["SQLite run history"]
    DB --> C["Baseline diff + slow drift"]
    C --> H["Self-contained HTML report"]
    C --> Slack["Optional Slack alert"]
    C --> CI["PR quality gate"]
    DB --> UI["Streamlit dashboard"]
```

## Operating the service

### Docker dashboard

```powershell
docker compose up --build -d
```

Open <http://localhost:8502>. Run the baseline prompt, then the candidate prompt from the sidebar to see regressions.

Stop without deleting data:

```powershell
docker compose down
```

### Local development

```powershell
uv sync --extra dev --extra dashboard
uv run model-guard run --prompt prompts/v1.yaml
uv run model-guard run --prompt prompts/v2_candidate.yaml --fail-on-critical
uv run streamlit run dashboard/app.py --server.port 8502
```

No key is required. The first run establishes a baseline. Every later run automatically compares with the latest stored run.

### Free local-LLM evaluation

If Ollama is installed locally:

```powershell
ollama pull llama3.2:3b
$env:MRG_PROVIDER = "ollama"
$env:MRG_MODEL = "llama3.2:3b"
$env:MRG_JUDGE = "ollama"
uv run model-guard run --prompt prompts/v1.yaml
```

### Optional OpenAI adapter

The adapter uses structured outputs through the Responses API. It is not used by tests, CI, Docker, or the free demo. Configuration follows the official [structured-output guide](https://developers.openai.com/api/docs/guides/structured-outputs) and the current [`gpt-4o-mini` model page](https://developers.openai.com/api/docs/models/gpt-4o-mini).

```powershell
$env:OPENAI_API_KEY = "your-key"
$env:MRG_PROVIDER = "openai"
$env:MRG_MODEL = "gpt-4o-mini"
uv sync --extra openai
uv run model-guard run --prompt prompts/v1.yaml
```

## Golden dataset governance

`data/golden_dataset_v1.json` contains 52 balanced cases across billing, technical, account, and general categories. Stable IDs allow exact pass-to-fail tracking. Difficulty covers easy, medium, hard, and adversarial cases; tags include typos, short messages, sarcasm, mixed language, ambiguity, and prompt injection.

The seed file is intentionally marked `needs_human_review`. A domain owner must review wording and labels before changing it to `human_verified`; evaluation quality is bounded by label quality. New cases should come from production failures, receive a stable ID and notes, and be reviewed separately from the prompt change they gate.

## Thresholds and merge behavior

- Pass requires exact category match and summary relevance at least `2/5` in the
  deterministic demo. Production teams should calibrate this value on reviewed labels.
- Pass-rate drop of at least 3 percentage points is a warning.
- Drop of at least 8 percentage points is critical and exits with code `2` under `--fail-on-critical`.
- A seven-run moving average below 85% creates a slow-drift warning.

Configure these with `MRG_SUMMARY_PASS_SCORE`, `MRG_WARNING_THRESHOLD`, `MRG_CRITICAL_THRESHOLD`, `MRG_DRIFT_WINDOW`, and `MRG_DRIFT_MINIMUM_PASS_RATE`.

## Slack

Set `MRG_SLACK_WEBHOOK_URL` to enable alerts. Webhooks are only called for warnings, critical regressions, or slow drift. The payload contains status, pass-rate delta, regression count, prompt/model metadata, and an optional report link. Secret values are never written to SQLite or reports.

## Quality checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest --cov=model_guard --cov-report=term-missing
docker compose config --quiet
```

Detailed implementation explanations, measured demo results, limitations, and interview answers are in [`INTERVIEW_PREP.md`](INTERVIEW_PREP.md).

## Security and production boundaries

The repository contains no credentials. Real production use additionally needs protected CI environments, secret rotation, webhook egress controls, dataset access policy, PII redaction, retry/rate-limit handling, trace retention, and human approval for baseline replacement. Deterministic rules mode proves pipeline behavior; it is not evidence of live-model quality.

## License

[MIT](LICENSE)
