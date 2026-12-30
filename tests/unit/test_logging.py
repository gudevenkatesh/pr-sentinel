"""Daily log file creation and appending."""

import io
import logging
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pr_sentinel.observability.logging import configure_logging


class LoggingTests(unittest.TestCase):
    def setUp(self) -> None:
        root = logging.getLogger()
        self.saved = root.handlers[:], root.level
        root.handlers = []
        self.addCleanup(self.restore)

    def restore(self) -> None:
        root = logging.getLogger()
        self.close_handlers()
        root.handlers, level = self.saved
        root.setLevel(level)

    @staticmethod
    def close_handlers() -> None:
        root = logging.getLogger()
        for handler in root.handlers[:]:
            root.removeHandler(handler)
            handler.close()

    def log_on(self, day: date, message: str, directory: Path) -> Path:
        with (patch("pr_sentinel.observability.logging.date") as clock,
              redirect_stderr(io.StringIO())):
            clock.today.return_value = day
            path = configure_logging(directory=directory)
            logging.getLogger("test").info(message)
        self.close_handlers()
        return path

    def test_same_day_appends_and_new_day_starts_a_new_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "logs"
            first = self.log_on(date(2026, 1, 2), "one", directory)
            again = self.log_on(date(2026, 1, 2), "two", directory)
            other = self.log_on(date(2026, 1, 3), "three", directory)

            self.assertEqual(first.name, "pr_sentinel_2026-01-02.log")
            self.assertEqual(first, again)
            self.assertEqual(other.name, "pr_sentinel_2026-01-03.log")
            text = first.read_text(encoding="utf-8")
            self.assertIn("INFO test: one", text)
            self.assertIn("INFO test: two", text)
            self.assertNotIn("three", text)


if __name__ == "__main__":
    unittest.main()
