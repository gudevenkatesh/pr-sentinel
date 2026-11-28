"""Use-case orchestration. Depends on domain ports, not concrete SDKs."""

from time import perf_counter
from uuid import uuid4

from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.domain.models import ReviewRequest, ReviewResult, TestResult
from pr_sentinel.domain.ports import RepositorySource, ReviewStore, TestRunner
from pr_sentinel.tools.registry import ReviewTools


class ReviewService:
    def __init__(self, source: RepositorySource, reviewer: ReviewerAgent,
                 verifier: VerifierAgent, runner: TestRunner, store: ReviewStore) -> None:
        self.source = source
        self.reviewer = reviewer
        self.verifier = verifier
        self.runner = runner
        self.store = store

    def review(self, request: ReviewRequest) -> ReviewResult:
        if request.post and not request.verify:
            raise ValueError("Posting requires verification")

        started = perf_counter()
        change = self.source.fetch(request.pr_url)
        with self.source.checkout(change) as checkout:
            tools = ReviewTools(checkout.root, change, self.runner, request.test_command)
            tests = (
                self.runner.run(checkout.root, request.test_command)
                if request.test_command
                else TestResult(status="not_run", exit_code=None, output="No test command configured")
            )
            candidates = self.reviewer.review(change, tools)
            verifications = (
                tuple(self.verifier.verify(finding, tools) for finding in candidates)
                if request.verify
                else ()
            )
            result = ReviewResult(
                run_id=uuid4().hex,
                change=change,
                candidates=candidates,
                verifications=verifications,
                tests=tests,
                elapsed_seconds=perf_counter() - started,
            )
            self.store.save(result)
            if request.post:
                confirmed = tuple(
                    verdict.finding for verdict in verifications if verdict.verified is True
                )
                if confirmed:
                    self.source.post(change, confirmed)
            return result
