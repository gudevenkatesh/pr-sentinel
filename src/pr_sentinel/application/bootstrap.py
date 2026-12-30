"""Composition root: the only place that selects concrete adapters."""
from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.application.settings import Settings
from pr_sentinel.integrations.github.client import GitHubSource
from pr_sentinel.providers.factory import create_provider
from pr_sentinel.sandbox.docker import DockerTestRunner
from pr_sentinel.storage.sqlite import SQLiteReviewStore


def build_application(settings: Settings) -> ReviewService:
    provider = create_provider(settings.provider, settings.model)
    return ReviewService(
        source=GitHubSource(),
        reviewer=ReviewerAgent(provider),
        verifier=VerifierAgent(provider),
        runner=DockerTestRunner(settings.sandbox_image),
        store=SQLiteReviewStore(settings.database),
    )
