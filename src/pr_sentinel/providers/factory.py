"""Select a provider without exposing SDK details to the agents."""
from pr_sentinel.domain.ports import ModelProvider
from pr_sentinel.providers.anthropic.client import AnthropicProvider
from pr_sentinel.providers.openai.client import OpenAIProvider


def create_provider(name: str, model: str) -> ModelProvider:
    # TODO: Implement this method.
    raise NotImplementedError
