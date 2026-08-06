from __future__ import annotations

import json
import re
from typing import Protocol

import httpx

from model_guard.config import Settings


class SummaryJudge(Protocol):
    name: str

    async def score(self, email: str, expected: str, actual: str) -> float: ...


def _terms(text: str) -> set[str]:
    stop = {"a", "an", "and", "are", "for", "i", "is", "it", "my", "of", "the", "to"}
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in stop}


class LexicalSummaryJudge:
    name = "lexical"

    async def score(self, email: str, expected: str, actual: str) -> float:
        del email
        expected_terms, actual_terms = _terms(expected), _terms(actual)
        if not expected_terms:
            return 1.0
        recall = len(expected_terms & actual_terms) / len(expected_terms)
        return round(1.0 + 4.0 * recall, 3)


class OllamaSummaryJudge:
    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.judge_model
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.timeout = settings.request_timeout_seconds

    async def score(self, email: str, expected: str, actual: str) -> float:
        prompt = (
            "Rate ACTUAL summary relevance from 1 to 5 against the EMAIL and REFERENCE. "
            'Return JSON only as {"score": number}.\n\n'
            f"EMAIL: {email}\nREFERENCE: {expected}\nACTUAL: {actual}"
        )
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "format": {
                        "type": "object",
                        "properties": {"score": {"type": "number"}},
                        "required": ["score"],
                    },
                    "messages": [{"role": "user", "content": prompt}],
                    "options": {"temperature": 0},
                },
            )
        response.raise_for_status()
        raw = response.json()["message"]["content"]
        return max(1.0, min(5.0, float(json.loads(raw)["score"])))


class OpenAISummaryJudge:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key, timeout=settings.request_timeout_seconds
        )
        self.model = settings.judge_model

    async def score(self, email: str, expected: str, actual: str) -> float:
        from pydantic import BaseModel, Field

        class Score(BaseModel):
            score: float = Field(ge=1, le=5)

        response = await self.client.responses.parse(
            model=self.model,
            input=(
                "Rate the ACTUAL summary's relevance from 1 to 5 against the EMAIL and REFERENCE.\n"
                f"EMAIL: {email}\nREFERENCE: {expected}\nACTUAL: {actual}"
            ),
            text_format=Score,
        )
        if response.output_parsed is None:
            raise ValueError("OpenAI judge returned no parsed score")
        return float(response.output_parsed.score)


def build_judge(settings: Settings) -> SummaryJudge:
    if settings.judge == "ollama":
        return OllamaSummaryJudge(settings)
    if settings.judge == "openai":
        return OpenAISummaryJudge(settings)
    return LexicalSummaryJudge()
