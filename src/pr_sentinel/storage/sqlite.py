"""SQLite adapter; construction has no filesystem side effects."""
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from pr_sentinel.domain.models import ReviewResult


class SQLiteReviewStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, result: ReviewResult) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS reviews (
                        run_id TEXT PRIMARY KEY,
                        payload TEXT NOT NULL
                    )
                """)
                connection.execute(
                    "INSERT INTO reviews (run_id, payload) VALUES (?, ?)",
                    (result.run_id, json.dumps(asdict(result))),
                )
