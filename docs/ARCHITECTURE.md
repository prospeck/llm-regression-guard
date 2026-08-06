# Architecture and engineering decisions

## System boundary

The system evaluates one LLM-powered feature: customer-support email classification. It
does not deploy the feature or automatically approve a new baseline. Its job is to convert
behavior into repeatable evidence, compare that evidence with the last approved behavior,
and fail CI when degradation exceeds policy.

```mermaid
sequenceDiagram
    participant CI as GitHub Actions
    participant Runner as Async runner
    participant Provider as Rules/Ollama/OpenAI
    participant Judge as Lexical/LLM judge
    participant Store as SQLite
    participant Report as HTML + Slack
    CI->>Runner: prompt + golden dataset
    loop bounded concurrent cases
        Runner->>Provider: classify(email)
        Provider-->>Runner: typed category, summary, usage
        Runner->>Judge: score summary relevance
        Judge-->>Runner: score 1..5
    end
    Runner->>Store: immutable run + case rows
    Store-->>Runner: previous baseline + history
    Runner->>Report: flips, deltas, trend, status
    Report-->>CI: exit 2 on critical
```

## Decisions

### Provider ports, not framework lock-in

`ClassifierProvider` and `SummaryJudge` are small protocols. The evaluation domain does not
import provider-specific response types. Rules mode makes CI fast, deterministic, and free;
Ollama exercises a real local model; OpenAI is an optional adapter. This is dependency
inversion applied to AI infrastructure.

### Typed outputs at the boundary

Pydantic validates categories, summaries, dataset shape, prompt shape, scores, and run
records. Invalid provider output becomes a failed case instead of silently corrupting the
report. Structured outputs reduce parsing ambiguity but do not prove semantic correctness,
which is why evaluation remains necessary.

### SQLite plus JSON

JSON/YAML keeps reviewed prompts and labels diffable in Git. SQLite supplies atomic writes,
queryable history, and zero-service local operation. Large organizations could replace the
store with Postgres or a warehouse without changing the runner contract.

### Two regression horizons

The immediate gate detects a candidate pass-rate fall of 3 percentage points (warning) or
8 points (critical). The seven-run moving average detects degradation distributed across
small changes. A single threshold cannot reliably represent both failure modes.

### Honest golden-data provenance

The seed data contains 52 balanced, realistic cases but is marked `needs_human_review`.
Calling machine-authored labels human verified would invalidate the portfolio claim. The
production workflow requires a domain owner to review labels, notes, and ambiguous-policy
choices before setting `human_verified`.

### Reports are self-contained

The report uses embedded CSS and SVG, so it can be downloaded as a CI artifact without a
running backend. The dashboard reads the same SQLite history and report files; it is a view,
not a second source of truth.

## Failure handling

- A provider timeout, invalid JSON, or schema violation is stored as a failed case.
- Concurrency is bounded to avoid rate-limit storms.
- Secrets are loaded from the environment and never serialized.
- Slack is optional and skipped safely when no webhook exists.
- A critical gate has a distinct nonzero exit code for CI.
- Baseline replacement is intentionally manual to prevent accepting degradation by rerun.

## Scaling path

For production scale, add provider retries with jitter, idempotency keys, cached outputs,
PII redaction, stratified confidence intervals, McNemar's test for paired categorical
outcomes, reviewer disagreement tracking, protected baseline artifacts, Postgres/object
storage, and observability traces. These are explicit extensions, not falsely claimed here.

