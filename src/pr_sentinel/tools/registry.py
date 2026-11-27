"""Explicit model-visible tool allowlist and dispatch."""
from pathlib import Path

from pr_sentinel.domain.models import ChangeSet
from pr_sentinel.domain.ports import TestRunner
from pr_sentinel.tools.repository import RepositoryReader


class ReviewTools:
    def __init__(self, root: Path, change: ChangeSet, runner: TestRunner,
                 test_command: str | None) -> None:
        self.reader = RepositoryReader(root)
        self.change = change
        self.runner = runner
        self.test_command = test_command

    @property
    def definitions(self) -> dict[str, dict]:
        # TODO: Implement this method.
        raise NotImplementedError


    def execute(self, name: str, arguments: dict) -> str:
        # TODO: Implement this method.
        raise NotImplementedError
