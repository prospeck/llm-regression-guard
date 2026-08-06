from __future__ import annotations

import json
from pathlib import Path

from model_guard.models import GoldenDataset


def load_dataset(path: Path) -> GoldenDataset:
    return GoldenDataset.model_validate_json(path.read_text(encoding="utf-8"))


def write_dataset(dataset: GoldenDataset, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dataset.model_dump(mode="json"), indent=2), encoding="utf-8")
