from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict

from model_guard.classifier import SupportEmailClassifier
from model_guard.judges import SummaryJudge
from model_guard.models import CaseResult, Category, GoldenCase, GoldenDataset, RunSummary


class EvaluationRunner:
    def __init__(
        self,
        classifier: SupportEmailClassifier,
        judge: SummaryJudge,
        *,
        concurrency: int,
        summary_pass_score: float,
    ) -> None:
        self.classifier = classifier
        self.judge = judge
        self.semaphore = asyncio.Semaphore(concurrency)
        self.summary_pass_score = summary_pass_score

    async def _run_case(self, case: GoldenCase) -> CaseResult:
        started = time.perf_counter()
        try:
            async with self.semaphore:
                response = await self.classifier.classify(case.input)
                summary_score = await self.judge.score(
                    case.input, case.expected.summary, response.output.summary
                )
            category_match = response.output.category == case.expected.category
            return CaseResult(
                case_id=case.id,
                category=case.expected.category,
                difficulty=case.expected_difficulty,
                email=case.input,
                expected=case.expected,
                actual=response.output,
                category_match=category_match,
                summary_score=summary_score,
                passed=category_match and summary_score >= self.summary_pass_score,
                latency_ms=(time.perf_counter() - started) * 1000,
                usage=response.usage,
                raw_output=response.raw_output,
            )
        except Exception as exc:
            return CaseResult(
                case_id=case.id,
                category=case.expected.category,
                difficulty=case.expected_difficulty,
                email=case.input,
                expected=case.expected,
                latency_ms=(time.perf_counter() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            )

    async def run(self, dataset: GoldenDataset) -> RunSummary:
        results = list(await asyncio.gather(*(self._run_case(case) for case in dataset.cases)))
        passed = sum(result.passed for result in results)
        by_category: dict[Category, list[CaseResult]] = defaultdict(list)
        for result in results:
            by_category[result.category].append(result)
        categories: tuple[Category, ...] = ("billing", "technical", "account", "general")
        category_accuracy = {
            category: (
                sum(item.category_match for item in by_category[category])
                / len(by_category[category])
                if by_category[category]
                else 0.0
            )
            for category in categories
        }
        count = max(1, len(results))
        return RunSummary(
            run_id=uuid.uuid4().hex[:12],
            prompt_version=self.classifier.prompt.version,
            prompt_path=str(self.classifier.prompt.source_path or ""),
            dataset_version=dataset.dataset_version,
            provider=self.classifier.provider.name,
            model=self.classifier.provider.model,
            total_cases=len(results),
            passed_cases=passed,
            pass_rate=passed / count,
            category_accuracy=category_accuracy,
            mean_summary_score=sum(result.summary_score for result in results) / count,
            mean_latency_ms=sum(result.latency_ms for result in results) / count,
            total_input_tokens=sum(result.usage.input_tokens for result in results),
            total_output_tokens=sum(result.usage.output_tokens for result in results),
            results=results,
        )
