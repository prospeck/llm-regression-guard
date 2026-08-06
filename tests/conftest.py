from __future__ import annotations

from pathlib import Path

import pytest

from model_guard.dataset import load_dataset
from model_guard.models import GoldenDataset
from model_guard.prompts import load_prompt


@pytest.fixture
def baseline_prompt():
    return load_prompt(Path("prompts/v1.yaml"))


@pytest.fixture
def candidate_prompt():
    return load_prompt(Path("prompts/v2_candidate.yaml"))


@pytest.fixture
def dataset() -> GoldenDataset:
    return load_dataset(Path("data/golden_dataset_v1.json"))
