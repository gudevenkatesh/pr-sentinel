"""Sandbox execution boundary, separate from application deployment."""
from pathlib import Path

from pr_sentinel.domain.models import TestResult


class DockerTestRunner:
    def __init__(self, image: str) -> None:
        self.image = image

    def run(self, root: Path, command: str) -> TestResult:
        # TODO: Implement this method.
        raise NotImplementedError
