# Interview Prep: Model Regression Detection System

Use this document from the top if you are new to the project. The first sections teach the
terms; the later sections give implementation details, run instructions, and interview
answers. Do not memorize every sentence. Understand the flow and practice explaining it in
your own words.

## 1. The 30-second explanation

I built a CI/CD quality gate for LLM-powered features. The example feature classifies support
emails and summarizes them. Whenever a prompt, model adapter, or evaluation dataset changes,
the system runs 52 stable cases asynchronously, validates structured outputs, scores category
accuracy and summary relevance, stores case-level results in SQLite, compares the candidate
with a baseline, detects both sudden regression and seven-run slow drift, generates an HTML
diff, optionally alerts Slack, and blocks a pull request on a critical drop. It runs for free
with deterministic rules or Ollama, and has an optional OpenAI adapter.

## 2. Definitions you must know first

### Artificial intelligence, machine learning, and an LLM

- **Artificial intelligence (AI)** is software performing tasks associated with human
  intelligence, such as language understanding or prediction.
- **Machine learning (ML)** learns behavior from data rather than encoding every rule by
  hand.
- **Large language model (LLM)** is a neural network trained on large text corpora to predict
  tokens. It can generate useful language, but its output is probabilistic and may be wrong.
- **Token** is a unit of text processed by a model. Cost and context limits are usually
  measured in tokens, not characters.
- **Inference** is running an already-trained model to produce an output.
- **Temperature** controls sampling randomness. Zero reduces variation but does not guarantee
  perfect determinism on every provider or hardware stack.

### Prompt and model behavior

- **Prompt** is the instruction and context sent to a model.
- **System prompt** is the high-priority instruction describing role, rules, and output format.
- **Few-shot examples** are example inputs and outputs included to demonstrate desired behavior.
- **Prompt versioning** stores prompts as reviewed artifacts with version, timestamp, owner,
  examples, and change ticket.
- **Structured output** constrains a response to a schema. Here the schema requires one of four
  categories and a non-empty one-sentence summary.
- **Hallucination** is plausible-looking output unsupported by the input or known facts.
- **Prompt injection** is untrusted input attempting to override higher-priority instructions.

### Evaluation language

- **Evaluation/eval** is a repeatable measurement of model behavior on test inputs.
- **Golden dataset** is a stable set of inputs with reviewed expected outputs. “Golden” means
  it is the comparison standard, not that it can never be corrected.
- **Test case** is one input, expected result, metadata, and stable ID.
- **Ground truth** is the expected answer accepted by reviewers.
- **Metric** is a numeric measurement such as accuracy, latency, or relevance.
- **Exact match** means candidate and expected values are identical. Category scoring uses it.
- **LLM-as-judge** asks another model to score an output. It handles semantic equivalence but
  adds cost, latency, nondeterminism, and possible judge bias.
- **Lexical judge** scores word overlap. It is free and deterministic but misses paraphrases.
- **False positive** is a gate reporting a problem that is not a meaningful quality issue.
- **False negative** is a real problem the gate fails to detect.
- **Regression** is a case that passed in the baseline and fails in the candidate.
- **Improvement** is a baseline failure that passes in the candidate.
- **Baseline** is the approved comparison run.
- **Candidate** is the new behavior being considered.
- **Pass rate** is passed cases divided by total cases.
- **Percentage point change** is direct subtraction between percentages. Moving from 80% to
  70% is a 10-point drop, not merely “10 percent” in precise reporting.
- **Drift** is degradation over time. Sudden drift appears in one change; slow drift accumulates.
- **Statistical significance** estimates whether a measured change is likely signal rather
  than noise. This project implements policy thresholds, not a formal significance test.

### Software and delivery language

- **CI (continuous integration)** automatically checks changes when code is pushed or a pull
  request is opened.
- **CD (continuous delivery/deployment)** prepares or releases validated changes.
- **Quality gate** converts metrics into pass, warning, or critical policy.
- **PR (pull request)** proposes a reviewed change before merge.
- **Artifact** is a file produced by CI, such as the HTML report.
- **Webhook** is an HTTP endpoint invoked when an event occurs. Slack incoming webhooks receive
  alert JSON.
- **API adapter** translates the project’s interface to a provider-specific API.
- **Protocol/interface** describes required behavior without tying callers to one implementation.
- **Dependency inversion** makes high-level evaluation logic depend on small interfaces rather
  than OpenAI, Ollama, or Slack details.
- **Async I/O** lets one process wait on many network calls without one thread per call.
- **Semaphore** limits concurrent operations to avoid rate limits and overload.
- **SQLite** is an embedded relational database stored in one file.
- **Docker image** is a reproducible packaged filesystem and runtime.
- **Container** is a running instance of an image.
- **Docker Compose** defines related containers, ports, environment, and storage.
- **Environment variable** is runtime configuration kept outside source code. Secrets belong
  here or in a secret manager, never in Git.

## 3. The feature under test

Input is a customer email. Output is JSON with:

```json
{
  "category": "billing | technical | account | general",
  "summary": "one sentence"
}
```

`billing` covers payments, refunds, invoices, charges, and subscriptions. `technical` covers
bugs, errors, crashes, APIs, uploads, and timeouts. `account` covers access, passwords, 2FA,
profiles, and account deletion. `general` covers feedback, availability, partnerships, or
questions that do not fit the other classes.

The contract matters because downstream routing may send billing mail to finance and account
mail to identity specialists. A fluent but wrongly categorized output is a product failure.

## 4. Architecture: follow one case end to end

```mermaid
flowchart TD
    A["Prompt YAML + golden JSON"] --> B["Pydantic validation"]
    B --> C["Async EvaluationRunner"]
    C --> D["SupportEmailClassifier"]
    D --> E{"ClassifierProvider"}
    E --> F["Rules"]
    E --> G["Ollama"]
    E --> H["OpenAI"]
    F --> I["ClassificationOutput"]
    G --> I
    H --> I
    I --> J{"SummaryJudge"}
    J --> K["Category exact match"]
    J --> L["Summary score 1-5"]
    K --> M["CaseResult"]
    L --> M
    M --> N["RunSummary"]
    N --> O["SQLite history"]
    O --> P["Baseline diff"]
    O --> Q["7-run moving average"]
    P --> R["HTML / Slack / PR comment / exit code"]
    Q --> R
```

1. YAML and JSON are loaded and schema validated.
2. The runner creates one bounded async task per case.
3. The classifier calls the configured provider behind a common protocol.
4. Pydantic validates the returned category and summary.
5. Category is exact-matched; a configured judge scores summary relevance from 1 to 5.
6. Latency, token usage, raw output, errors, and scores become a `CaseResult`.
7. The runner aggregates 52 results into a `RunSummary`.
8. `RunStore` commits the run and individual cases to SQLite.
9. Comparison finds pass-to-fail and fail-to-pass flips by stable ID.
10. Policy assigns pass, warning, or critical and separately evaluates rolling drift.
11. A self-contained report is written; Slack and CI consume the same comparison.

## 5. Tech stack and why each choice exists

| Technology | Job | Reason |
|---|---|---|
| Python 3.11+ | application language | mature ML/API ecosystem and strong async support |
| Pydantic v2 | contracts/settings | rejects malformed prompt, data, provider, and run objects |
| YAML | versioned prompts | readable reviews and metadata beside prompt text |
| JSON | golden dataset | portable, diffable, stable case IDs |
| SQLite | run history | transactional and requires no server |
| `asyncio` | batch execution | overlaps provider wait time |
| `httpx` | Ollama/Slack HTTP | async client with timeouts and explicit failures |
| Jinja2 | HTML report | safe escaping and self-contained output |
| Streamlit | dashboard | fast internal visualization without a separate frontend API |
| Ollama | free real LLM | local inference without paid credentials |
| OpenAI SDK | optional provider | recognizable production adapter with typed structured output |
| pytest | tests | fixtures, async support, coverage integration |
| Ruff | lint/format | fast, consistent static quality checks |
| mypy | type checking | catches incompatible contracts before runtime |
| uv | environments/lockfile | fast reproducible dependency installation |
| Docker/Compose | packaging | reviewer starts the same runtime with one command |
| GitHub Actions | CI gate | free hosted automation integrated with PR status |

DeepEval/RAGAS was not made mandatory because this classifier is not a RAG system and the
core evaluation logic is deliberately visible. A custom evaluator demonstrates how the
metrics, baselines, flips, and policies actually work. A framework adapter can be added later.

## 6. Golden dataset design

There are 52 cases: 13 for each category. Cases include easy, medium, hard, and adversarial
difficulty; short emails, typos, sarcasm, Spanish/mixed language, multi-intent ambiguity, and
prompt injection. Each has:

- a stable ID such as `billing-010`;
- original email input;
- expected typed output;
- difficulty;
- notes explaining why it matters;
- tags for slice analysis.

Balanced categories prevent overall accuracy from hiding a neglected minority class. Stable
IDs make exact flips and historical trends possible. Notes preserve reviewer intent when a
label looks ambiguous months later.

Important honesty point: the included dataset was created for the project and is marked
`needs_human_review`. Before claiming “human-verified ground truth,” personally review every
case or have a domain expert do so and record reviewer/date/version. In production, add failed
real examples only after privacy review and independent labeling.

## 7. Metrics and formulas

### Category accuracy

For each case, `category_match = actual_category == expected_category`. Per-category accuracy
is matches in that category divided by cases in that category.

### Summary relevance

The free lexical judge removes common stop words, calculates expected-term recall, and maps it
to 1-5:

```text
score = 1 + 4 * |expected_terms intersect actual_terms| / |expected_terms|
```

It is deliberately a deterministic offline approximation. Ollama/OpenAI judges can evaluate
semantic paraphrases, but should themselves be calibrated against human ratings.

### Case pass

A case passes only when category exact-match is true, summary score is at least the configured
threshold (2.0 for the deterministic demo), and no provider/judge error occurred.

### Run thresholds

```text
delta = candidate_pass_rate - baseline_pass_rate
warning if delta <= -0.03
critical if delta <= -0.08
```

These are practical policy thresholds, not claims of statistical significance. With only 52
cases, use paired tests and confidence intervals before making high-stakes production claims.

### Slow drift

After at least seven stored runs, calculate the mean of the last seven pass rates. A mean below
85% triggers slow-drift warning even if the latest run alone is not a warning. The window and
threshold are environment-configurable.

### Operational measurements

Latency is wall-clock duration for provider plus judge per case. Token counts are provider
reported when available and estimated by rules mode. Aggregate input/output tokens help
forecast cost, but rules estimates are not billing evidence.

## 8. Why the demo catches a regression

The approved prompt prioritizes a billing intent when an email mentions both a checkout crash
and a card charge. The candidate says any technical symptom should dominate. It therefore
misroutes several billing/account cases to technical.

Verified deterministic result:

| Run | Passed | Pass rate | Outcome |
|---|---:|---:|---|
| v1 baseline | 42/52 | 80.8% | baseline established |
| v2 risky candidate | 37/52 | 71.2% | critical |
| Delta | -5 cases | -9.6 points | exceeds 8-point threshold |

These numbers prove pipeline behavior on the included fixture. They do not claim that GPT or
Llama has this accuracy.

## 9. Every important file

| File | Responsibility |
|---|---|
| `src/model_guard/models.py` | Pydantic domain contracts and literal types |
| `config.py` | `MRG_` environment configuration and threshold validation |
| `prompts.py` | YAML prompt loading with source tracking |
| `dataset.py` | JSON dataset loading/saving |
| `providers.py` | rules, Ollama, OpenAI adapters and provider factory |
| `classifier.py` | thin feature wrapper binding prompt to provider |
| `judges.py` | lexical, Ollama, OpenAI relevance judges |
| `runner.py` | bounded async execution and run aggregation |
| `storage.py` | SQLite schema, transactions, JSON snapshots, history reads |
| `comparison.py` | deltas and exact regression/improvement flips |
| `drift.py` | rolling-average policy |
| `reporting.py` | escaped HTML, SVG trend, Markdown CI summary |
| `alerts.py` | optional Slack block payload and webhook send |
| `cli.py` | orchestration and CI exit semantics |
| `prompts/*.yaml` | approved baseline and risky candidate examples |
| `data/*.json` | 52-case versioned evaluation fixture |
| `dashboard/app.py` | interactive run/history/report interface |
| `scripts/demo_runs.py` | clean two-run deterministic demonstration |
| `tests/` | contracts, adapters, runner, storage, diff, drift, report, CLI tests |
| `.github/workflows/ci.yml` | lint, format, types, tests, Compose, Docker build |
| `prompt-regression.yml` | PR eval, artifact, idempotent comment, merge block |
| `Dockerfile` | multi-stage non-root dashboard image |
| `docker-compose.yml` | dashboard plus optional local-LLM profile |
| `.env.example` | safe configuration names without secrets |
| `uv.lock` | exact dependency resolution |
| `docs/ARCHITECTURE.md` | detailed boundaries and trade-offs |
| `docs/CASE_STUDY.md` | portfolio narrative with measured fixture result |
| `docs/DEMO_SCRIPT.md` | three-minute recording plan |

## 10. How it was built, chronologically

1. Defined the typed input/output contract and four category taxonomy.
2. Stored prompt instructions, examples, ownership, and change metadata in YAML.
3. Created balanced versioned cases with stable IDs and difficult input slices.
4. Added a provider protocol so evaluation code does not depend on one vendor.
5. Implemented free deterministic rules first to make pipeline tests reproducible.
6. Added Ollama and optional OpenAI structured-output adapters.
7. Implemented lexical and LLM-based judge ports.
8. Built bounded concurrent execution with exception isolation per case.
9. Aggregated category, summary, latency, token, and failure dimensions.
10. Added normalized SQLite history and complete JSON snapshots.
11. Compared stable case IDs to identify regressions and improvements.
12. Added configurable immediate and rolling-drift policies.
13. Generated standalone HTML and Markdown outputs from the same report object.
14. Added optional Slack alerting without persisting the secret.
15. Exposed CLI exit code 2 so CI can block critical behavior.
16. Added a Streamlit dashboard for running prompts and inspecting evidence.
17. Containerized the application with a non-root runtime user.
18. Added GitHub workflows, automated tests, lint, formatting, types, and coverage.
19. Ran the end-to-end baseline/candidate fixture and recorded only verified numbers.

## 11. Run it after restarting your laptop

### Easiest: Docker

1. Start Docker Desktop and wait until it says the engine is running.
2. Open PowerShell.
3. Run:

```powershell
cd "C:\Users\taran\Documents\Playground\Projects\llm-regression-guard"
docker compose up --build -d
```

4. Open <http://localhost:8502>.
5. Choose `v1.yaml` and click **Run evaluation**.
6. Choose `v2_candidate.yaml` and click **Run evaluation**.
7. Compare pass rate, failures, and HTML report tabs.
8. When finished, stop containers without deleting history:

```powershell
docker compose down
```

On later days, if the image already exists, `docker compose up -d` is sufficient. Use
`--build` only after code/dependency changes or if the image is missing.

### Fast command-line demo

```powershell
cd "C:\Users\taran\Documents\Playground\Projects\llm-regression-guard"
uv sync --extra dev --extra dashboard
uv run python scripts/demo_runs.py
Start-Process .\reports\latest.html
```

### Local dashboard without Docker

```powershell
uv run streamlit run dashboard/app.py --server.port 8502
```

Stop it with `Ctrl+C` in that PowerShell window.

### Real local LLM, still free

Install Ollama, then:

```powershell
ollama pull llama3.2:3b
$env:MRG_PROVIDER = "ollama"
$env:MRG_MODEL = "llama3.2:3b"
$env:MRG_JUDGE = "ollama"
uv run model-guard run --prompt prompts/v1.yaml
```

Local results depend on hardware/model version and should be reported separately from the
deterministic fixture.

## 12. Configuration reference

All settings use the `MRG_` prefix: database/report paths, prompt/dataset path, provider/model,
judge/judge model, Ollama URL, concurrency, request timeout, summary threshold, warning and
critical thresholds, drift window/minimum, Slack webhook, and report base URL. See
`.env.example` for exact names. `OPENAI_API_KEY` is only required for optional OpenAI mode.

Never commit `.env`, webhook URLs, API keys, customer emails, or production outputs. GitHub
secrets should provide Slack/provider credentials to CI.

## 13. Testing strategy

The suite validates prompt/data schema and stable IDs; prompt-sensitive provider behavior;
lexical scoring; mocked Ollama success/failure; async aggregation; SQLite round-trip; first-run
behavior; critical regressions; slow drift; escaped report output; Slack no-op/send behavior;
and CLI history. CI additionally runs Ruff, formatting, mypy, 80% coverage minimum, Compose
validation, and Docker build.

Unit tests are not live-provider proof. A complete release matrix distinguishes:

- static checks and deterministic tests;
- Docker build/start/health;
- local Ollama smoke/full evaluation;
- optional paid provider evaluation;
- real Slack delivery;
- GitHub PR permission/comment/merge-block behavior.

## 14. Trade-offs and limitations

- The lexical judge undervalues valid paraphrases. LLM judges improve semantics but introduce
  their own bias and variance.
- Fifty-two cases are useful for a portfolio fixture, not enough for strong confidence across
  languages and customer populations.
- Rules mode tests infrastructure, not an LLM’s intelligence.
- Simple policy thresholds are understandable but not statistically rigorous.
- SQLite is excellent for one process; distributed workers need a shared transactional store.
- The latest stored run is automatically used locally. Production should compare against an
  explicitly approved immutable baseline artifact.
- Slack delivery and OpenAI behavior require real credentials and were designed to be optional.
- Customer emails may contain PII; production ingestion needs redaction, retention, and access
  controls.

## 15. Strong interview questions and answers

**Why not just inspect a few outputs manually?**

Manual review is valuable but inconsistent and does not measure the same cases on every
change. This system makes review reproducible and shows exact behavioral diffs; humans still
own labels and approval.

**Why is a prompt treated like code?**

It changes application behavior and can introduce regressions. Version, ownership, review,
tests, artifacts, and rollback are therefore appropriate controls.

**Why evaluate multiple dimensions?**

Accuracy alone misses unusable summaries, cost explosions, slow responses, and provider
errors. Product quality is multi-dimensional.

**Why async batching?**

Provider calls are network-bound. While one request waits, the event loop can progress others.
The semaphore gives throughput without uncontrolled concurrency.

**How do you avoid flaky CI with LLMs?**

The default gate is deterministic and free. For real-model gates I would use low temperature,
structured outputs, retries, cached baseline outputs, repeated sampling for unstable cases,
and policy based on confidence rather than one sample.

**Why track case flips?**

Aggregate accuracy tells whether something changed; flips tell reviewers what changed. Stable
IDs also allow slice analysis and regression tests from production incidents.

**Why use pass-rate thresholds rather than fail on any case?**

LLMs and judges can vary, and not all cases have equal business impact. Thresholds reduce
noise. A mature version also assigns severity weights and zero-tolerance safety cases.

**How would you add statistical significance?**

Use paired outcomes because baseline and candidate see identical cases. McNemar's test fits
binary pass/fail flips; bootstrap confidence intervals fit aggregate score differences. Report
effect size and interval, not only a p-value.

**How do you prevent a bad baseline from becoming accepted?**

Store baseline identity separately, require protected human approval, retain immutable reports,
and never promote merely because a new run is latest. The local latest-run behavior is a demo
convenience and documented production gap.

**Why slow drift?**

Several individually acceptable small drops can compound. A rolling window observes the
longer horizon independently of per-change policy.

**How would this scale to many features?**

Add feature IDs, per-feature schemas/datasets/policies, a provider registry, distributed jobs,
Postgres/object storage, cached inference, and a central dashboard. Keep the runner and result
contracts feature-agnostic.

**How would you evaluate summaries better?**

Build human-rated pairs, calibrate an LLM judge to reviewer agreement, use rubric dimensions
such as correctness, completeness, concision, and policy compliance, run multiple judge samples
where necessary, and audit disagreement slices.

**What security issues matter?**

PII in emails, prompt injection, secrets in logs, malicious HTML, dependency risk, webhook
egress, excessive data retention, and reviewer access. This report HTML escapes dynamic values
and the repo does not store credentials, but production needs a complete data policy.

**What are you most proud of?**

The system distinguishes immediate regression from slow drift and gives reviewers case-level
evidence. I also kept the free deterministic path honest: it proves CI mechanics, while real
provider quality is reported as a separate verification layer.

## 16. Resume bullets

Use measured, qualified wording:

- Built a typed LLM regression CI system that evaluates 52 versioned support cases, captures
  accuracy/relevance/latency/token metrics, and surfaces exact pass-to-fail behavior changes.
- Implemented configurable 3/8-point quality gates plus seven-run drift detection; the included
  reproducible fixture blocks a deliberately risky prompt after a verified 9.6-point drop.
- Shipped provider-independent rules, Ollama, and optional OpenAI adapters, SQLite history,
  HTML/Streamlit reporting, Slack integration, Docker packaging, and GitHub PR automation.
- Maintained 20 automated tests with 87% measured source coverage and static type/lint gates.

Do not say the dataset is human verified until you actually perform and record that review. Do
not present deterministic fixture accuracy as GPT/Llama accuracy.

## 17. Final speaking checklist

Before the interview, be able to draw the architecture without reading, explain one case from
input to CI exit code, distinguish percentage from percentage points, explain why paired
evaluation matters, state the verified demo numbers, name two limitations, propose a production
baseline approval flow, and run the dashboard yourself once.

