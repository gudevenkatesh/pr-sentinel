"""SQLite adapter; construction has no filesystem side effects."""
from pathlib import Path

from pr_sentinel.domain.models import ReviewResult


class SQLiteReviewStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, result: ReviewResult) -> None:
        # TODO: Implement this method.
        raise NotImplementedError
