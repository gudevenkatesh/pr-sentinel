"""Use-case orchestration. Depends on domain ports, not concrete SDKs."""

from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.domain.models import ReviewRequest, ReviewResult
from pr_sentinel.domain.ports import RepositorySource, ReviewStore, TestRunner


class ReviewService:
    def __init__(self, source: RepositorySource, reviewer: ReviewerAgent,
                 verifier: VerifierAgent, runner: TestRunner, store: ReviewStore) -> None:
        self.source = source
        self.reviewer = reviewer
        self.verifier = verifier
        self.runner = runner
        self.store = store

    def review(self, request: ReviewRequest) -> ReviewResult:
        # TODO: Implement this method.
        raise NotImplementedError
