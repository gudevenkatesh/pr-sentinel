"""Paired runner delegates to the same application used by the CLI."""
from dataclasses import dataclass, replace

from evals.datasets.schema import EvalCase
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.domain.models import ReviewResult, Verification
from pr_sentinel.tools.registry import ReviewTools


@dataclass(frozen=True)
class PairedResult:
    case_id: str
    single: ReviewResult
    verified: ReviewResult | None  # None when the verifier was skipped.


class PairedRunner:
    def __init__(self, application: ReviewService) -> None:
        self.application = application

    def run(self, case: EvalCase, verify: bool = True) -> PairedResult:
        """Review once, so both results share the same candidate findings.

        Two separate reviews could differ by chance, which would look like an
        effect of the verifier.
        """
        result = self.application.review(replace(case.request, verify=verify, post=False))
        return PairedResult(case.case_id, replace(result, verifications=()),
                            result if verify else None)

    def check_false_claim(self, case: EvalCase) -> Verification:
        """Give the case's known-false claim straight to the verifier."""
        if case.false_claim is None:
            raise ValueError(f"{case.case_id} has no false claim")
        application = self.application
        change = application.source.fetch(case.request.pr_url)
        with application.source.checkout(change) as checkout:
            tools = ReviewTools(checkout.root, change, application.runner, None)
            return application.verifier.verify(case.false_claim, tools)
