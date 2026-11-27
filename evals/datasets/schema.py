"""Ground truth is kept outside the agent-visible review request."""
from dataclasses import dataclass

from pr_sentinel.domain.models import ReviewRequest


@dataclass(frozen=True)
class ExpectedFinding:
    file: str
    start_line: int
    end_line: int
    category: str


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    request: ReviewRequest
    expected: tuple[ExpectedFinding, ...]
