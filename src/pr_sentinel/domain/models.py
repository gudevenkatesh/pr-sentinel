"""Provider-independent domain data. No SDK or infrastructure imports."""
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    severity: Severity
    title: str
    reasoning: str

    def __post_init__(self) -> None:
        if type(self.line) is not int or self.line < 1:
            raise ValueError("Finding line must be a positive integer")
        if not isinstance(self.severity, Severity):
            raise ValueError("Finding severity must be a Severity")
        for value in (self.file, self.title, self.reasoning):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Finding text fields must be nonempty strings")


@dataclass(frozen=True)
class ReviewRequest:
    pr_url: str
    test_command: str | None = None
    verify: bool = True
    post: bool = False


@dataclass(frozen=True)
class ChangeSet:
    pr_url: str
    title: str
    base_sha: str
    head_sha: str
    diff: str
    changed_files: tuple[str, ...]


@dataclass(frozen=True)
class Checkout:
    root: Path
    change: ChangeSet


@dataclass(frozen=True)
class TestResult:
    status: str
    exit_code: int | None
    output: str


@dataclass(frozen=True)
class Verification:
    finding: Finding
    verified: bool
    reasoning: str


@dataclass(frozen=True)
class ReviewResult:
    run_id: str
    change: ChangeSet
    candidates: tuple[Finding, ...]
    verifications: tuple[Verification, ...]
    tests: TestResult
    elapsed_seconds: float

    @property
    def verified_findings(self) -> tuple[Finding, ...]:
        """Return explicitly confirmed findings in verification order."""
        return tuple(
            verdict.finding for verdict in self.verifications
            if verdict.verified is True
        )
