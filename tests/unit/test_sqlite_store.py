"""Verify SQLite persistence of a complete review result."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pr_sentinel.domain.models import (
    ChangeSet, Finding, ReviewResult, Severity, TestResult, Verification,
)
from pr_sentinel.storage.sqlite import SQLiteReviewStore


class SQLiteReviewStoreTests(unittest.TestCase):
    def test_save_creates_database_and_preserves_review_details(self) -> None:
        finding = Finding("src/example.py", 12, Severity.HIGH, "Bug", "Reason")
        result = ReviewResult(
            run_id="run-1",
            change=ChangeSet("https://github.com/o/r/pull/1", "Fix", "base", "head",
                             "diff text", ("src/example.py",)),
            candidates=(finding,),
            verifications=(Verification(finding, True, "Confirmed"),),
            tests=TestResult("passed", 0, "ok"),
            elapsed_seconds=1.5,
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "reviews.sqlite3"
            store = SQLiteReviewStore(path)
            self.assertFalse(path.exists())

            store.save(result)

            with closing(sqlite3.connect(path)) as connection:
                row = connection.execute(
                    "SELECT payload FROM reviews WHERE run_id = ?", (result.run_id,)
                ).fetchone()

            self.assertIsNotNone(row)
            saved = json.loads(row[0])
            self.assertEqual(saved["change"]["head_sha"], "head")
            self.assertEqual(saved["candidates"][0]["severity"], "high")
            self.assertIs(saved["verifications"][0]["verified"], True)
            self.assertEqual(saved["tests"]["status"], "passed")


if __name__ == "__main__":
    unittest.main()
