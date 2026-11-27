"""Configuration parsing; environment values are read only at startup."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    provider: str = "anthropic"
    model: str = ""
    database: Path = Path("var/traces.sqlite3")
    sandbox_image: str = "pr-sentinel-sandbox:local"

    def __post_init__(self) -> None:
        # TODO: Implement this method.
        raise NotImplementedError


    @classmethod
    def from_env(cls) -> "Settings":
        # TODO: Implement this method.
        raise NotImplementedError
