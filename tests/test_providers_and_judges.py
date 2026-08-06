from __future__ import annotations

import json

import httpx
import pytest

from model_guard.config import Settings
from model_guard.judges import LexicalSummaryJudge, OllamaSummaryJudge, build_judge
from model_guard.providers import OllamaProvider, RuleBasedProvider, build_provider


@pytest.mark.asyncio
async def test_rules_provider_respects_prompt_priority(baseline_prompt, candidate_prompt) -> None:
    provider = RuleBasedProvider()
    email = "The checkout page crashed and my card has a pending charge."
    baseline = await provider.classify(baseline_prompt, email)
    candidate = await provider.classify(candidate_prompt, email)
    assert baseline.output.category == "billing"
    assert candidate.output.category == "technical"
    assert baseline.usage.total_tokens > 0


@pytest.mark.asyncio
async def test_rules_provider_covers_all_categories(baseline_prompt) -> None:
    provider = RuleBasedProvider()
    inputs = {
        "billing": "Please refund this invoice charge.",
        "technical": "The app crashes with error 500.",
        "account": "My account password is locked.",
        "general": "What are your support hours?",
    }
    for category, email in inputs.items():
        result = await provider.classify(baseline_prompt, email)
        assert result.output.category == category


@pytest.mark.asyncio
async def test_lexical_judge_scores_overlap() -> None:
    judge = LexicalSummaryJudge()
    strong = await judge.score("ignored", "duplicate subscription charge", "subscription charge")
    weak = await judge.score("ignored", "duplicate subscription charge", "password reset")
    assert 1 <= weak < strong <= 5


def test_provider_and_judge_factories() -> None:
    assert build_provider(Settings(provider="rules")).name == "rules"
    assert build_judge(Settings(judge="lexical")).name == "lexical"


@pytest.mark.asyncio
async def test_ollama_provider_parses_structured_response(monkeypatch, baseline_prompt) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({"category": "billing", "summary": "Refund requested."})
                },
                "prompt_eval_count": 11,
                "eval_count": 4,
            },
        )

    transport = httpx.MockTransport(handler)
    real_client = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    provider = OllamaProvider(Settings(provider="ollama", model="llama3.2:3b"))
    result = await provider.classify(baseline_prompt, "refund please")
    assert result.output.category == "billing"
    assert result.usage.total_tokens == 15


@pytest.mark.asyncio
async def test_ollama_judge_clamps_score(monkeypatch) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": '{"score": 9}'}})

    transport = httpx.MockTransport(handler)
    real_client = httpx.AsyncClient

    def client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    judge = OllamaSummaryJudge(Settings(judge="ollama"))
    assert await judge.score("email", "expected", "actual") == 5.0
