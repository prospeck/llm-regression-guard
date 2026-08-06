from __future__ import annotations

import sqlite3
from pathlib import Path

from model_guard.models import RunSummary

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    dataset_version TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    pass_rate REAL NOT NULL,
    mean_summary_score REAL NOT NULL,
    mean_latency_ms REAL NOT NULL,
    total_cases INTEGER NOT NULL,
    run_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at DESC);
CREATE TABLE IF NOT EXISTS case_results (
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    category TEXT NOT NULL,
    passed INTEGER NOT NULL,
    category_match INTEGER NOT NULL,
    summary_score REAL NOT NULL,
    latency_ms REAL NOT NULL,
    result_json TEXT NOT NULL,
    PRIMARY KEY (run_id, case_id),
    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);
"""


class RunStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def save(self, run: RunSummary) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run.run_id,
                    run.created_at.isoformat(),
                    run.prompt_version,
                    run.dataset_version,
                    run.provider,
                    run.model,
                    run.pass_rate,
                    run.mean_summary_score,
                    run.mean_latency_ms,
                    run.total_cases,
                    run.model_dump_json(),
                ),
            )
            connection.executemany(
                """INSERT INTO case_results VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        run.run_id,
                        result.case_id,
                        result.category,
                        int(result.passed),
                        int(result.category_match),
                        result.summary_score,
                        result.latency_ms,
                        result.model_dump_json(),
                    )
                    for result in run.results
                ],
            )

    def get(self, run_id: str) -> RunSummary | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT run_json FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return RunSummary.model_validate_json(row["run_json"]) if row else None

    def latest(self) -> RunSummary | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT run_json FROM runs ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        return RunSummary.model_validate_json(row["run_json"]) if row else None

    def list(self, limit: int = 20) -> list[RunSummary]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT run_json FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [RunSummary.model_validate_json(row["run_json"]) for row in rows]
