"""GitHub adapter boundary: PR metadata, isolated checkout, and inline reviews."""
from pr_sentinel.domain.models import ChangeSet, Checkout, Finding
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import os
import json
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator
from urllib.error import HTTPError, URLError
from pr_sentinel.domain.errors import SentinelError


def _right_side_lines(diff: str) -> set[tuple[str, int]]:
    """Collect commentable head-side lines from unified diff hunks."""
    anchors: set[tuple[str, int]] = set()
    path = None
    line = 0
    remaining = 0
    for text in diff.splitlines():
        if text.startswith("diff --git "):
            path, remaining = None, 0
        elif remaining and text.startswith((" ", "+")):
            if path is not None:
                anchors.add((path, line))
            line += 1
            remaining -= 1
        elif text.startswith("+++ "):
            name = text[4:]
            if name.startswith('"'):
                # Decode Git's quoted UTF-8 path bytes, including octal escapes.
                import ast
                name = ast.literal_eval("b" + name).decode("utf-8")
            path = name[2:] if name.startswith("b/") else None
        elif text.startswith("@@ "):
            hunk = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", text)
            if hunk:
                line = int(hunk[1])
                remaining = int(hunk[2]) if hunk[2] is not None else 1
    return anchors


class GitHubSource:
    def fetch(self, pr_url: str) -> ChangeSet:
        parsed = urlsplit(pr_url)
        match = re.fullmatch(
            r"/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)/?",
            parsed.path,
        )
        if parsed.scheme != "https" or parsed.netloc != "github.com" or match is None or parsed.query or parsed.fragment:
            raise ValueError("Expected a GitHub pull request URL")
        owner, repo, number = match.groups()
        endpoint = f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}"
        headers = {"User-Agent": "pr-sentinel"}
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        def get(url: str, accept: str) -> bytes:
            request = Request(url, headers={**headers, "Accept": accept})
            with urlopen(request, timeout=20) as response:
                return response.read()
        metadata = json.loads(get(endpoint, "application/vnd.github+json"))
        diff = get(endpoint, "application/vnd.github.diff").decode(
            "utf-8", errors="replace"
        )
        changed_files = []
        page = 1
        while True:
            url = f"{endpoint}/files?per_page=100&page={page}"
            files = json.loads(get(url, "application/vnd.github+json"))
            changed_files.extend(item["filename"] for item in files)
            if(len(files)) < 100:
                break
            page = page + 1
        if len(changed_files) != metadata["changed_files"]:
            raise RuntimeError("PR changed while its files were being fetched")
        changeset = ChangeSet(pr_url, metadata['title'], metadata['base']['sha'], metadata['head']['sha'], diff, tuple(changed_files))
        return changeset

    @contextmanager
    def checkout(self, change: ChangeSet) -> Iterator[Checkout]:
        parsed = urlsplit(change.pr_url)
        match = re.fullmatch(
            r"/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)/?",
            parsed.path,
        )
        if parsed.scheme != "https" or parsed.netloc != "github.com" or match is None or parsed.query or parsed.fragment:
            raise ValueError("Expected a GitHub pull request URL")

        owner, repo, number = match.groups()
        remote = f"https://github.com/{owner}/{repo}.git"

        with TemporaryDirectory(prefix="pr-sentinel-") as directory:
            root = Path(directory) / "repo"

            # git clone
            subprocess.run(
                ["git", "clone", "--no-checkout", "--depth", "1", remote, str(root)],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
            # git fetch
            subprocess.run(
                ["git", "fetch", "--depth", "1", "origin", f"pull/{number}/head"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )

            #git rev-parse
            actual_sha = subprocess.run(
                ["git", "rev-parse", "FETCH_HEAD"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            ).stdout.strip()

            if actual_sha != change.head_sha:
                raise RuntimeError("PR head changed since fetch; fetch the PR again")

            #git checkout
            subprocess.run(
                ["git", "checkout", "--detach", actual_sha],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )

            yield Checkout(root=root, change=change)


    def post(self, change: ChangeSet, findings: tuple[Finding, ...]) -> None:
        """Publish caller-verified findings as one comment review, without retries."""
        if not findings:
            return
        parsed = urlsplit(change.pr_url)
        match = re.fullmatch(
            r"/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)/?",
            parsed.path,
        )
        if (parsed.scheme != "https" or parsed.netloc != "github.com"
                or match is None or parsed.query or parsed.fragment):
            raise ValueError("Expected a GitHub pull request URL")
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if not token:
            raise ValueError("GITHUB_TOKEN is required to post review comments")
        anchors = _right_side_lines(change.diff)
        comments = []
        for finding in findings:
            if (finding.file not in change.changed_files
                    or (finding.file, finding.line) not in anchors):
                raise ValueError("Finding must reference a head-side line in the captured PR diff")
            comments.append({
                "path": finding.file, "line": finding.line, "side": "RIGHT",
                "body": f"[{finding.severity.value}] {finding.title}\n\n{finding.reasoning}",
            })
        owner, repo, number = match.groups()
        endpoint = f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}"
        headers = {
            "User-Agent": "pr-sentinel", "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        }
        try:
            with urlopen(Request(endpoint, headers=headers), timeout=20) as response:
                metadata = json.loads(response.read())
            if (metadata["state"] != "open" or metadata["head"]["sha"] != change.head_sha
                    or metadata["base"]["sha"] != change.base_sha):
                raise ValueError("PR is closed or its revision changed; review it again before posting")
            payload = {
                "commit_id": change.head_sha, "event": "COMMENT",
                "body": "Automated review by PR Sentinel; findings checked by its verifier.",
                "comments": comments,
            }
            request = Request(endpoint + "/reviews", headers=headers,
                              data=json.dumps(payload).encode("utf-8"), method="POST")
            with urlopen(request, timeout=20) as response:
                response.read()
        except HTTPError as exc:
            raise SentinelError(f"GitHub review request failed (HTTP {exc.code})") from exc
        except (URLError, TimeoutError) as exc:
            raise SentinelError(
                "GitHub review request failed; check GitHub before retrying because posting may have succeeded"
            ) from exc
