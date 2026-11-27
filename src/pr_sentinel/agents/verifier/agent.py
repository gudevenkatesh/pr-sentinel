"""Independent skeptical pass with the same repository tools."""

from pr_sentinel.domain.models import Finding, Verification
from pr_sentinel.domain.ports import ModelProvider, ToolExecutor


class VerifierAgent:
    def __init__(self, provider: ModelProvider) -> None:
        self.provider = provider

    def verify(self, finding: Finding, tools: ToolExecutor) -> Verification:
        # TODO: Implement this method.
        raise NotImplementedError
