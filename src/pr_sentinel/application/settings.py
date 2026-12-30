"""Configuration parsing; environment values are read only at startup."""
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from pr_sentinel.domain.errors import ConfigurationError


@dataclass(frozen=True)
class Settings:
    provider: str = "anthropic"
    model: str = ""
    database: Path = Path("var/traces.sqlite3")
    sandbox_image: str = "pr-sentinel-sandbox:local"

    def __post_init__(self) -> None:
        if not isinstance(self.provider, str) or self.provider.strip().lower() not in {
            "anthropic", "openai",
        }:
            raise ConfigurationError(
                "Provider must be either 'anthropic' or 'openai'"
            )
        if not isinstance(self.model, str) or not self.model.strip():
            raise ConfigurationError("Model must be configured")
        if not isinstance(self.database, Path):
            raise ConfigurationError("Database must be a filesystem path")
        if not isinstance(self.sandbox_image, str) or not self.sandbox_image.strip():
            raise ConfigurationError("Sandbox image must be configured")


    @classmethod
    def from_env(cls) -> "Settings":
        values: dict[str, object] = {
            "provider": cls.provider,
            "model": cls.model,
            "database": cls.database,
            "sandbox_image": cls.sandbox_image,
        }
        config_path = Path(os.getenv("PR_SENTINEL_CONFIG", "config.toml"))
        if config_path.exists():
            try:
                with config_path.open("rb") as config_file:
                    document = tomllib.load(config_file)
            except (OSError, tomllib.TOMLDecodeError) as exc:
                raise ConfigurationError(
                    f"Could not read configuration file: {config_path}"
                ) from exc
            section = document.get("pr_sentinel", {})
            if not isinstance(section, dict):
                raise ConfigurationError("[pr_sentinel] must be a TOML table")
            for key in values:
                if key in section:
                    value = section[key]
                    if not isinstance(value, str):
                        raise ConfigurationError(
                            f"Configuration value '{key}' must be a string"
                        )
                    values[key] = Path(value) if key == "database" else value

        environment_values = {
            "provider": os.getenv("PR_SENTINEL_PROVIDER"),
            "model": os.getenv("PR_SENTINEL_MODEL"),
            "database": os.getenv("PR_SENTINEL_DATABASE"),
            "sandbox_image": os.getenv("PR_SENTINEL_SANDBOX_IMAGE"),
        }
        for key, value in environment_values.items():
            if value is not None:
                values[key] = Path(value) if key == "database" else value

        return cls(
            provider=values["provider"],
            model=values["model"],
            database=values["database"],
            sandbox_image=values["sandbox_image"],
        )
