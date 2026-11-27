"""Anthropic SDK adapter boundary. SDK/tool-loop implementation is pending."""
from pr_sentinel.domain.ports import ToolExecutor


class AnthropicProvider:
    def __init__(self, model: str) -> None:
        self.model = model

    def generate(self, *, system: str, prompt: str, tools: ToolExecutor) -> str:
        # TODO: Implement this method.
        raise NotImplementedError
