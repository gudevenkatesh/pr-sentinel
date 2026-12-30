"""Logging setup belongs at the process entry point."""

import logging
from datetime import date
from pathlib import Path

LOG_DIRECTORY = Path("var/logs")


def configure_logging(verbose: bool = False, directory: Path = LOG_DIRECTORY) -> Path:
    """Log to the terminal and to one file per day; return the file's path."""
    directory.mkdir(parents=True, exist_ok=True)
    log_file = directory / f"pr_sentinel_{date.today().isoformat()}.log"
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    return log_file
