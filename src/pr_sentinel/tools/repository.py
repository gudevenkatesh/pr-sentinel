"""Read-only repository access with path and output bounds."""
from pathlib import Path


class RepositoryReader:
    def __init__(self, root: Path) -> None:
        self.root = root

    def resolve(self, relative: str) -> Path:
        # TODO: Implement this method.
        raise NotImplementedError


    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        # TODO: Implement this method.
        raise NotImplementedError
