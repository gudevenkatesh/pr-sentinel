"""Configuration validation and environment loading tests."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pr_sentinel.application.settings import Settings
from pr_sentinel.domain.errors import ConfigurationError


class SettingsTests(unittest.TestCase):
    def test_loads_required_and_optional_values_from_environment(self) -> None:
        values = {
            "PR_SENTINEL_PROVIDER": "openai",
            "PR_SENTINEL_MODEL": "gpt-test",
            "PR_SENTINEL_DATABASE": "var/reviews.sqlite3",
            "PR_SENTINEL_SANDBOX_IMAGE": "sandbox:test",
        }
        values["PR_SENTINEL_CONFIG"] = "missing-config.toml"
        with patch.dict(os.environ, values, clear=True):
            settings = Settings.from_env()

        self.assertEqual(settings.provider, "openai")
        self.assertEqual(settings.model, "gpt-test")
        self.assertEqual(settings.database, Path("var/reviews.sqlite3"))
        self.assertEqual(settings.sandbox_image, "sandbox:test")

    def test_uses_defaults_for_optional_values(self) -> None:
        with patch.dict(os.environ, {
            "PR_SENTINEL_CONFIG": "missing-config.toml",
            "PR_SENTINEL_MODEL": "claude-test",
        }, clear=True):
            settings = Settings.from_env()

        self.assertEqual(settings.provider, "anthropic")
        self.assertEqual(settings.database, Path("var/traces.sqlite3"))
        self.assertEqual(settings.sandbox_image, "pr-sentinel-sandbox:local")

    def test_loads_config_and_environment_overrides_config(self) -> None:
        config = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False)
        try:
            config.write(
                "[pr_sentinel]\n"
                "provider = 'openai'\n"
                "model = 'config-model'\n"
                "database = 'config.sqlite3'\n"
                "sandbox_image = 'config:image'\n"
            )
            config.flush()
            config.close()
            with patch.dict(os.environ, {
                "PR_SENTINEL_CONFIG": config.name,
                "PR_SENTINEL_MODEL": "environment-model",
            }, clear=True):
                settings = Settings.from_env()
        finally:
            Path(config.name).unlink(missing_ok=True)

        self.assertEqual(settings.provider, "openai")
        self.assertEqual(settings.model, "environment-model")
        self.assertEqual(settings.database, Path("config.sqlite3"))
        self.assertEqual(settings.sandbox_image, "config:image")

    def test_rejects_invalid_config(self) -> None:
        config = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False)
        try:
            config.write("[pr_sentinel\n")
            config.flush()
            config.close()
            with patch.dict(os.environ, {"PR_SENTINEL_CONFIG": config.name}, clear=True):
                with self.assertRaisesRegex(ConfigurationError, "configuration file"):
                    Settings.from_env()
        finally:
            Path(config.name).unlink(missing_ok=True)

    def test_requires_model(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "Model"):
            Settings()

    def test_rejects_unknown_provider(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "Provider"):
            Settings(provider="gemini", model="model")


if __name__ == "__main__":
    unittest.main()
