from __future__ import annotations

from pathlib import Path

import yaml

from model_guard.models import PromptConfig


def load_prompt(path: Path) -> PromptConfig:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Prompt must be a YAML mapping: {path}")
    return PromptConfig.model_validate({**payload, "source_path": path})
