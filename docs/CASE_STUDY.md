# Case study: stopping a prompt regression before merge

## Problem

Prompt changes look like text edits but behave like code changes with a nondeterministic
runtime. Teams often review wording without measuring downstream behavior. A change that
helps one class can silently damage another.

## Intervention

The approved prompt prioritizes billing when an email describes both a failed checkout and
a charge. The candidate prompt over-prioritizes technical symptoms. Both prompts are run
over the identical 52-case dataset with identical deterministic inference and scoring.

## Reproducible result

On the included rules-mode demo, the baseline passes 42/52 cases (80.8%). The deliberately
risky candidate passes 37/52 (71.2%): a -9.6 percentage-point regression. That exceeds the
8-point critical threshold, produces case-level old/new diffs, and returns exit code 2 when
the gate flag is enabled.

These figures validate the pipeline and its policy behavior, not the quality of a commercial
LLM. Real-model quality must be measured separately with Ollama or a configured provider,
and the seed labels require human review before production claims.

## Outcome

The report makes the regression actionable: reviewers can see which stable case IDs flipped,
the two structured outputs, category-level damage, latency, token estimates, and run trend.
GitHub Actions uploads the report, posts a PR summary, and blocks critical changes.

## Design choice worth discussing

Slow drift is separate from the immediate gate. Seven changes that each fall just below a
per-change warning can still leave the feature materially worse. A rolling average provides
a second detection horizon while keeping the individual PR threshold understandable.

