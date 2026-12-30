"""Read-only repository access with path and output bounds."""
from pathlib import Path
import logging
import subprocess

MAX_FILE_BYTES = 1_000_000
MAX_LINES = 400
MAX_OUTPUT_CHARS = 16_000

logger = logging.getLogger(__name__)


class RepositoryReader:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Repository root must be a directory")

    def resolve(self, relative: str) -> Path:
        """Resolve a relative source path without leaving the checkout."""
        if not isinstance(relative, str) or not relative.strip():
            raise ValueError("Expected a nonempty relative file path")
        candidate = Path(relative)
        if candidate.anchor or candidate.drive:
            raise ValueError("Expected a relative file path")
        target = (self.root / candidate).resolve(strict=True)
        if target == self.root or self.root not in target.parents:
            raise ValueError("Expected a file path inside the repository")
        if any(part.lower() == ".git" for part in target.relative_to(self.root).parts):
            raise ValueError("Git metadata is not source context")
        if not target.is_file():
            raise ValueError("Expected a regular file")
        try:
            tracked = subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--",
                 target.relative_to(self.root).as_posix()],
                cwd=self.root, capture_output=True, timeout=15, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Tracked-file check timed out") from exc
        if tracked.returncode != 0:
            raise ValueError("Expected a tracked repository file")
        return target


    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        """Return numbered UTF-8 source lines from a bounded line range."""
        logger.info("Repository file requested: path=%s lines=%s-%s", path, start_line, end_line)
        if (type(start_line) is not int or type(end_line) is not int
                or start_line < 1 or end_line < start_line
                or end_line - start_line + 1 > MAX_LINES):
            logger.warning("Repository file request rejected: path=%s lines=%s-%s", path,
                           start_line, end_line)
            raise ValueError("Request between 1 and 400 ordered lines")
        target = self.resolve(path)
        logger.debug("Reading repository file: file=%s lines=%s-%s", target, start_line, end_line)
        if target.stat().st_size > MAX_FILE_BYTES:
            raise ValueError("File exceeds the context size limit")
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        returned_end = min(end_line, len(lines))
        result = "\n".join(
            f"{number}: {lines[number - 1]}"
            for number in range(start_line, returned_end + 1)
        )
        if len(result) > MAX_OUTPUT_CHARS:
            logger.info("Repository file read complete: file=%s requested_lines=%s-%s "
                        "returned_lines=%s-%s output_truncated=True",
                        target, start_line, end_line, start_line, returned_end)
            return result[:MAX_OUTPUT_CHARS] + "\n[output truncated; request a narrower range]"
        logger.info("Repository file read complete: file=%s requested_lines=%s-%s "
                    "returned_lines=%s-%s output_truncated=False",
                    target, start_line, end_line, start_line, returned_end)
        return result
