"""Errors shared across application boundaries."""


class SentinelError(Exception):
    """Base class for errors that can be reported by the CLI."""


class ConfigurationError(SentinelError):
    """Invalid application configuration."""


class IntegrationNotImplementedError(SentinelError):
    """An external adapter has been wired but has not been implemented."""


class InvalidAgentOutputError(SentinelError):
    """The model response does not satisfy the domain contract."""


class ModelProviderError(SentinelError):
    """The model provider could not complete a bounded conversation."""
