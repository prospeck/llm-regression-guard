from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from model_guard.config import Settings
from model_guard.dataset import load_dataset
from model_guard.models import ClassificationOutput, GoldenDataset
from model_guard.prompts import load_prompt


def test_versioned_prompt_loads_with_examples() -> None:
    prompt = load_prompt(Path("prompts/v1.yaml"))
    assert prompt.version == "support-classifier-v1.0.0"
    assert len(prompt.examples) == 4
    assert prompt.metadata["category_priority"][0] == "billing"


def test_golden_dataset_has_balanced_stable_cases() -> None:
    dataset = load_dataset(Path("data/golden_dataset_v1.json"))
    assert len(dataset.cases) == 52
    assert dataset.review_status == "needs_human_review"
    counts = {
        category: sum(case.expected.category == category for case in dataset.cases)
        for category in ("billing", "technical", "account", "general")
    }
    assert counts == {"billing": 13, "technical": 13, "account": 13, "general": 13}
    assert {case.expected_difficulty for case in dataset.cases} == {
        "easy",
        "medium",
        "hard",
        "adversarial",
    }


def test_duplicate_case_ids_are_rejected(dataset: GoldenDataset) -> None:
    payload = dataset.model_dump(mode="json")
    payload["cases"][1]["id"] = payload["cases"][0]["id"]
    with pytest.raises(ValidationError, match="must be unique"):
        GoldenDataset.model_validate(payload)


def test_invalid_category_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ClassificationOutput(category="sales", summary="Sales question")  # type: ignore[arg-type]


def test_dataset_file_must_be_valid_json(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps({"dataset_version": "v1"}), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_dataset(path)


def test_threshold_order_is_validated() -> None:
    with pytest.raises(ValidationError, match="warning_threshold"):
        Settings(warning_threshold=0.1, critical_threshold=0.05)
