from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Protocol

import httpx

from model_guard.config import Settings
from model_guard.models import (
    Category,
    ClassificationOutput,
    PromptConfig,
    ProviderResponse,
    UsageMetrics,
)


class ClassifierProvider(Protocol):
    name: str
    model: str

    async def classify(self, prompt: PromptConfig, email: str) -> ProviderResponse: ...


KEYWORDS: dict[Category, tuple[str, ...]] = {
    "billing": (
        "bill",
        "charged",
        "charge",
        "refund",
        "invoice",
        "payment",
        "price",
        "subscription",
        "cobro",
        "factura",
        "money",
        "card",
        "renewal",
    ),
    "technical": (
        "error",
        "bug",
        "crash",
        "broken",
        "loading",
        "login page",
        "api",
        "timeout",
        "sync",
        "upload",
        "download",
        "app",
        "screen",
        "code",
        "500",
        "429",
    ),
    "account": (
        "account",
        "password",
        "email address",
        "locked",
        "sign in",
        "2fa",
        "verification",
        "delete my",
        "profile",
        "username",
        "access",
    ),
    "general": (
        "hours",
        "where",
        "feature",
        "feedback",
        "thanks",
        "hello",
        "partnership",
        "roadmap",
        "available",
        "question",
        "contact",
    ),
}


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)?", text.lower())


def _summary(email: str, limit: int = 18) -> str:
    words = email.replace("\n", " ").split()
    summary = " ".join(words[:limit]).strip(" ,;:-")
    if len(words) > limit:
        summary += "…"
    if summary and summary[-1] not in ".!?…":
        summary += "."
    return summary or "Customer sent an empty-looking message."


class RuleBasedProvider:
    """Deterministic prompt-sensitive adapter for free CI and regression demos."""

    name = "rules"
    model = "deterministic-rules-v1"

    async def classify(self, prompt: PromptConfig, email: str) -> ProviderResponse:
        lowered = email.lower()
        counts: dict[Category, int] = {
            category: sum(lowered.count(term) for term in terms)
            for category, terms in KEYWORDS.items()
        }
        priority: Sequence[Category] = prompt.metadata.get(
            "category_priority", ["billing", "account", "technical", "general"]
        )
        dominant: Category | None = prompt.metadata.get("dominant_category")
        if dominant is not None and counts[dominant] > 0:
            category = dominant
        else:
            category = max(priority, key=lambda item: (counts[item], -priority.index(item)))
        if counts[category] == 0:
            category = "general"
        output = ClassificationOutput(category=category, summary=_summary(email))
        input_tokens = len(_tokens(prompt.system_prompt + " " + email))
        output_tokens = len(_tokens(output.summary)) + 1
        return ProviderResponse(
            output=output,
            usage=UsageMetrics(input_tokens=input_tokens, output_tokens=output_tokens),
            raw_output=output.model_dump_json(),
        )


class OllamaProvider:
    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.model
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.timeout = settings.request_timeout_seconds

    async def classify(self, prompt: PromptConfig, email: str) -> ProviderResponse:
        examples = "\n".join(
            f"INPUT: {example.input}\nOUTPUT: {json.dumps(example.output)}"
            for example in prompt.examples
        )
        schema = ClassificationOutput.model_json_schema()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "format": schema,
                    "messages": [
                        {"role": "system", "content": prompt.system_prompt},
                        {"role": "user", "content": f"{examples}\n\nEMAIL:\n{email}"},
                    ],
                    "options": {"temperature": 0},
                },
            )
        response.raise_for_status()
        payload = response.json()
        raw = str(payload["message"]["content"])
        return ProviderResponse(
            output=ClassificationOutput.model_validate_json(raw),
            usage=UsageMetrics(
                input_tokens=int(payload.get("prompt_eval_count", 0)),
                output_tokens=int(payload.get("eval_count", 0)),
            ),
            raw_output=raw,
        )


class OpenAIProvider:
    """Optional OpenAI Responses API adapter; never needed by the default path."""

    name = "openai"

    def __init__(self, settings: Settings) -> None:
        from openai import AsyncOpenAI

        self.model = settings.model
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key, timeout=settings.request_timeout_seconds
        )

    async def classify(self, prompt: PromptConfig, email: str) -> ProviderResponse:
        response = await self.client.responses.parse(
            model=self.model,
            input=[
                {"role": "system", "content": prompt.system_prompt},
                {"role": "user", "content": email},
            ],
            text_format=ClassificationOutput,
        )
        output = response.output_parsed
        if output is None:
            raise ValueError("OpenAI returned no parsed classification")
        usage = response.usage
        return ProviderResponse(
            output=output,
            usage=UsageMetrics(
                input_tokens=int(usage.input_tokens) if usage else 0,
                output_tokens=int(usage.output_tokens) if usage else 0,
            ),
            raw_output=response.output_text,
        )


def build_provider(settings: Settings) -> ClassifierProvider:
    if settings.provider == "ollama":
        return OllamaProvider(settings)
    if settings.provider == "openai":
        return OpenAIProvider(settings)
    return RuleBasedProvider()
