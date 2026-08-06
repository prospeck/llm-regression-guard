from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def run(prompt: str) -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "model_guard.cli",
            "run",
            "--prompt",
            prompt,
            "--provider",
            "rules",
            "--model",
            "deterministic-rules-v1",
            "--judge",
            "lexical",
        ],
        check=True,
        env={**os.environ, "MRG_DATABASE_PATH": "runtime/demo.db"},
    )


def main() -> None:
    database = Path("runtime/demo.db")
    if database.exists():
        database.unlink()
    run("prompts/v1.yaml")
    run("prompts/v2_candidate.yaml")
    print("Demo complete. Open reports/latest.html or start the Streamlit dashboard.")


if __name__ == "__main__":
    main()
