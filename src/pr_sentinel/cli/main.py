"""CLI entry point and error presentation."""

import argparse
import json
import sys
from dataclasses import asdict

from dotenv import load_dotenv

from pr_sentinel.application.bootstrap import build_application
from pr_sentinel.application.settings import Settings
from pr_sentinel.domain.errors import SentinelError
from pr_sentinel.domain.models import ReviewRequest
from pr_sentinel.observability.logging import configure_logging


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review a GitHub pull request")
    parser.add_argument("pr_url", help="GitHub pull request URL")
    parser.add_argument("--test-command", help="Command to run in the test sandbox")
    parser.add_argument("--no-verify", action="store_false", dest="verify",
                        help="Skip the independent verification pass")
    parser.add_argument("--post", action="store_true",
                        help="Publish verified findings to the pull request")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging")
    args = parser.parse_args(argv)

    if args.post and not args.verify:
        parser.error("--post requires verification; remove --no-verify")

    try:
        # Existing environment values win; utf-8-sig tolerates a Windows BOM.
        load_dotenv(".env", encoding="utf-8-sig")
        configure_logging(args.verbose)
        application = build_application(Settings.from_env())
        result = application.review(ReviewRequest(
            pr_url=args.pr_url,
            test_command=args.test_command,
            verify=args.verify,
            post=args.post,
        ))
    except (SentinelError, ValueError, OSError, NotImplementedError) as exc:
        print(f"error: {exc or 'Application component is not implemented yet'}",
              file=sys.stderr)
        return 1

    payload = asdict(result)
    payload["change"].pop("diff", None)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0
