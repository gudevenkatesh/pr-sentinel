"""Load saved PR cases and serve them to the application as a repository source."""
import hashlib
import json
import re
import subprocess
import tarfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from evals.datasets.schema import EvalCase, ExpectedFinding
from pr_sentinel.agents.parsing import parse_finding
from pr_sentinel.domain.models import ChangeSet, Checkout, Finding, ReviewRequest

DATASET = Path(__file__).parent / "public_pr_cases"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _verify_checksums(directory: Path) -> None:
    for name, expected in _read_json(directory / "checksums.json").items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"{directory.name}/{name} does not match its checksum")


def load_cases(root: Path = DATASET) -> tuple[EvalCase, ...]:
    """Load every case directory in name order."""
    cases = []
    for metadata_path in sorted(root.glob("*/metadata.json")):
        directory = metadata_path.parent
        _verify_checksums(directory)
        labels = _read_json(directory / "labels.json")
        claim_path = directory / "false_claim.json"
        cases.append(EvalCase(
            case_id=directory.name,
            request=ReviewRequest(pr_url=_read_json(metadata_path)["url"]),
            expected=tuple(
                ExpectedFinding(item["file"], item["start_line"], item["end_line"],
                                item["category"])
                for item in labels["expected"]
            ),
            label_status=labels["label_status"],
            false_claim=parse_finding(_read_json(claim_path)) if claim_path.exists() else None,
        ))
    if not cases:
        raise ValueError(f"No evaluation cases found in {root}")
    return tuple(cases)


class SnapshotSource:
    """RepositorySource backed by saved diffs and archives; it never uses the network."""

    def __init__(self, root: Path = DATASET) -> None:
        self._directories = {
            _read_json(path)["url"]: path.parent for path in root.glob("*/metadata.json")
        }

    def fetch(self, pr_url: str) -> ChangeSet:
        directory = self._directories[pr_url]
        metadata = _read_json(directory / "metadata.json")
        diff = (directory / "change.diff").read_bytes().decode("utf-8", errors="replace")
        return ChangeSet(
            pr_url=pr_url,
            # The agent sees the title, so it must not hint at the expected answer.
            title=f"{metadata['repo']} pull request {metadata['pr']}",
            base_sha=metadata["base"],
            head_sha=metadata["head"],
            diff=diff,
            changed_files=tuple(re.findall(r"^diff --git a/.+ b/(.+?)\r?$", diff, re.MULTILINE)),
        )

    @contextmanager
    def checkout(self, change: ChangeSet) -> Iterator[Checkout]:
        archive_path = self._directories[change.pr_url] / "head.tar.gz"
        with TemporaryDirectory(prefix="pr-sentinel-eval-") as temporary:
            with tarfile.open(archive_path) as archive:
                archive.extractall(temporary, filter="data")
            # GitHub archives contain one top-level directory.
            root, = Path(temporary).iterdir()
            # Repository tools only read tracked files, so stage everything.
            for arguments in (["init", "--quiet"],
                              ["-c", "core.autocrlf=false", "-c", "core.longpaths=true",
                               "add", "--all", "--force"]):
                subprocess.run(["git", *arguments], cwd=root, check=True,
                               capture_output=True, timeout=120)
            yield Checkout(root=root, change=change)

    def post(self, change: ChangeSet, findings: tuple[Finding, ...]) -> None:
        raise RuntimeError("Evaluation runs never post to GitHub")
