"""Application assembly without starting a review or creating a database."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.application.bootstrap import build_application
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.application.settings import Settings
from pr_sentinel.integrations.github.client import GitHubSource
from pr_sentinel.sandbox.docker import DockerTestRunner
from pr_sentinel.storage.sqlite import SQLiteReviewStore


class BootstrapTests(unittest.TestCase):
    def test_assembles_dependencies_without_starting_a_review(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "var" / "reviews.sqlite3"
            settings = Mock(spec=Settings)
            settings.provider = "openai"
            settings.model = "example-model"
            settings.sandbox_image = "sandbox:test"
            settings.database = database
            provider = Mock()

            with patch("pr_sentinel.application.bootstrap.create_provider",
                       return_value=provider) as factory:
                application = build_application(settings)

            factory.assert_called_once_with("openai", "example-model")
            self.assertIsInstance(application, ReviewService)
            self.assertIsInstance(application.source, GitHubSource)
            self.assertIsInstance(application.reviewer, ReviewerAgent)
            self.assertIsInstance(application.verifier, VerifierAgent)
            self.assertIs(application.reviewer.provider, provider)
            self.assertIs(application.verifier.provider, provider)
            self.assertIsInstance(application.runner, DockerTestRunner)
            self.assertEqual(application.runner.image, "sandbox:test")
            self.assertIsInstance(application.store, SQLiteReviewStore)
            self.assertEqual(application.store.path, database)
            self.assertFalse(database.exists())


if __name__ == "__main__":
    unittest.main()
