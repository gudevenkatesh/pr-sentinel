"""Paired runner delegates to the same application used by the CLI."""
from dataclasses import dataclass

from evals.datasets.schema import EvalCase
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.domain.models import ReviewResult


@dataclass(frozen=True)
class PairedResult:
    case_id: str
    single: ReviewResult
    verified: ReviewResult


class PairedRunner:
    def __init__(self, application: ReviewService) -> None:
        self.application = application

    def run(self, case: EvalCase) -> PairedResult:
        # TODO: Implement this method.
        raise NotImplementedError
