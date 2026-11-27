"""GitHub adapter boundary: PR metadata, isolated checkout, and inline reviews."""
from typing import ContextManager

from pr_sentinel.domain.models import ChangeSet, Checkout, Finding


class GitHubSource:
    def fetch(self, pr_url: str) -> ChangeSet:
        # TODO: Implement this method.
        raise NotImplementedError


    def checkout(self, change: ChangeSet) -> ContextManager[Checkout]:
        # TODO: Implement this method.
        raise NotImplementedError


    def post(self, change: ChangeSet, findings: tuple[Finding, ...]) -> None:
        # TODO: Implement this method.
        raise NotImplementedError
