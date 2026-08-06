from __future__ import annotations

from model_guard.models import PromptConfig, ProviderResponse
from model_guard.providers import ClassifierProvider


class SupportEmailClassifier:
    def __init__(self, provider: ClassifierProvider, prompt: PromptConfig) -> None:
        self.provider = provider
        self.prompt = prompt

    async def classify(self, email: str) -> ProviderResponse:
        return await self.provider.classify(self.prompt, email)
