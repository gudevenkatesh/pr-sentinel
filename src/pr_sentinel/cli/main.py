"""CLI entry point and error presentation."""

from pr_sentinel.application.bootstrap import build_application
from pr_sentinel.application.settings import Settings
from pr_sentinel.domain.models import ReviewRequest
from pr_sentinel.observability.logging import configure_logging


def main(argv: list[str] | None = None) -> int:
    # TODO: Implement this method.
    raise NotImplementedError
