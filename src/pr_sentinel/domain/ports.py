"""Dependency contracts implemented by providers and infrastructure adapters."""
from pathlib import Path
from typing import ContextManager, Protocol

from pr_sentinel.domain.models import (
    ChangeSet, Checkout, Finding, ReviewResult, TestResult,
)


class ToolExecutor(Protocol):
    @property
    def definitions(self) -> dict[str, dict]: ...

    def execute(self, name: str, arguments: dict) -> str: ...


class ModelProvider(Protocol):
    def generate(self, *, system: str, prompt: str, tools: ToolExecutor) -> str:
        """Execute a bounded model/tool conversation and return final JSON."""
        ...


class RepositorySource(Protocol):

    def fetch(self, pr_url: str) -> ChangeSet: ...

    def checkout(self, change: ChangeSet) -> ContextManager[Checkout]: ...

    def post(self, change: ChangeSet, findings: tuple[Finding, ...]) -> None:
        """Publish findings against the captured head commit."""
        ...


class TestRunner(Protocol):
    def run(self, root: Path, command: str) -> TestResult: ...


class ReviewStore(Protocol):
    def save(self, result: ReviewResult) -> None: ...
