"""CLI argument, wiring, and output behavior without external integrations."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from dotenv import load_dotenv

from pr_sentinel.cli.main import main
from pr_sentinel.domain.models import (
    ChangeSet, Finding, ReviewResult, Severity, TestResult, Verification,
)


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        # Never load the developer's real .env during tests.
        dotenv = patch("pr_sentinel.cli.main.load_dotenv")
        self.load_dotenv = dotenv.start()
        self.addCleanup(dotenv.stop)
        finding = Finding("a.py", 3, Severity.HIGH, "Bug", "Reason")
        self.result = ReviewResult(
            run_id="run-1",
            change=ChangeSet("https://github.com/o/r/pull/1", "Fix", "base",
                             "head", "large diff", ("a.py",)),
            candidates=(finding,),
            verifications=(Verification(finding, True, "Confirmed"),),
            tests=TestResult("not_run", None, ""),
            elapsed_seconds=1.0,
        )

    def test_review_request_and_json_output(self) -> None:
        output = io.StringIO()
        application = Mock()
        application.review.return_value = self.result
        with (patch("pr_sentinel.cli.main.configure_logging") as logging,
              patch("pr_sentinel.cli.main.Settings.from_env") as from_env,
              patch("pr_sentinel.cli.main.build_application", return_value=application) as build,
              redirect_stdout(output)):
            status = main(["https://github.com/o/r/pull/1", "--test-command", "pytest",
                           "--no-verify", "--verbose"])

        self.assertEqual(status, 0)
        logging.assert_called_once_with(True)
        build.assert_called_once_with(from_env.return_value)
        request = application.review.call_args.args[0]
        self.assertEqual(request.pr_url, "https://github.com/o/r/pull/1")
        self.assertEqual(request.test_command, "pytest")
        self.assertFalse(request.verify)
        self.assertFalse(request.post)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["run_id"], "run-1")
        self.assertEqual(payload["candidates"][0]["severity"], "high")
        self.assertNotIn("diff", payload["change"])

    def test_post_without_verification_fails_before_startup(self) -> None:
        error = io.StringIO()
        with (patch("pr_sentinel.cli.main.Settings.from_env") as from_env,
              redirect_stderr(error), self.assertRaises(SystemExit) as exit_result):
            main(["https://github.com/o/r/pull/1", "--post", "--no-verify"])
        self.assertEqual(exit_result.exception.code, 2)
        self.assertIn("--post requires verification", error.getvalue())
        from_env.assert_not_called()

    def test_application_error_is_reported_to_stderr(self) -> None:
        error = io.StringIO()
        with (patch("pr_sentinel.cli.main.configure_logging"),
              patch("pr_sentinel.cli.main.Settings.from_env",
                    side_effect=ValueError("Bad configuration")),
              redirect_stderr(error)):
            status = main(["https://github.com/o/r/pull/1"])
        self.assertEqual(status, 1)
        self.assertIn("error: Bad configuration", error.getvalue())

    def test_env_file_is_loaded_without_overriding_the_shell(self) -> None:
        seen = {}

        def capture():
            seen.update(os.environ)
            raise ValueError("stop")

        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("OPENAI_API_KEY=from-file\nGITHUB_TOKEN=from-file\n",
                                encoding="utf-8-sig")
            self.load_dotenv.side_effect = (
                lambda path, **options: load_dotenv(Path(directory) / path, **options))
            with (patch.dict(os.environ, {"GITHUB_TOKEN": "from-shell"}, clear=True),
                  patch("pr_sentinel.cli.main.configure_logging"),
                  patch("pr_sentinel.cli.main.Settings.from_env", side_effect=capture),
                  redirect_stderr(io.StringIO())):
                main(["https://github.com/o/r/pull/1"])
        self.assertEqual(seen["OPENAI_API_KEY"], "from-file")
        self.assertEqual(seen["GITHUB_TOKEN"], "from-shell")


if __name__ == "__main__":
    unittest.main()
