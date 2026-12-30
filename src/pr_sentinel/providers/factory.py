"""Select a provider without exposing SDK details to the agents."""
from pr_sentinel.domain.errors import ConfigurationError
from pr_sentinel.domain.ports import ModelProvider
from pr_sentinel.providers.anthropic.client import AnthropicProvider
from pr_sentinel.providers.openai.client import OpenAIProvider


def create_provider(name: str, model: str) -> ModelProvider:
    if not isinstance(name, str) or not name.strip():
        raise ConfigurationError("Provider name must be configured")
    if not isinstance(model, str) or not model.strip():
        raise ConfigurationError("Model name must be configured")

    provider_name = name.strip().lower()
    model_name = model.strip()
    if provider_name == "openai":
        return OpenAIProvider(model_name)
    if provider_name == "anthropic":
        return AnthropicProvider(model_name)
    raise ConfigurationError(f"Unsupported provider: {name}")
