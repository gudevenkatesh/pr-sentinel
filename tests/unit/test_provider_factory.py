"""Provider selection and configuration validation."""

import unittest

from pr_sentinel.domain.errors import ConfigurationError
from pr_sentinel.providers.anthropic.client import AnthropicProvider
from pr_sentinel.providers.factory import create_provider
from pr_sentinel.providers.openai.client import OpenAIProvider


class ProviderFactoryTests(unittest.TestCase):
    def test_selects_openai_and_anthropic(self) -> None:
        openai = create_provider(" OpenAI ", " example-model ")
        anthropic = create_provider("anthropic", "claude-example")

        self.assertIsInstance(openai, OpenAIProvider)
        self.assertEqual(openai.model, "example-model")
        self.assertIsInstance(anthropic, AnthropicProvider)
        self.assertEqual(anthropic.model, "claude-example")

    def test_rejects_missing_or_unsupported_configuration(self) -> None:
        for name, model in (("", "model"), ("openai", ""),
                            ("unsupported", "model"), (None, "model")):
            with self.subTest(name=name, model=model), self.assertRaises(ConfigurationError):
                create_provider(name, model)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
