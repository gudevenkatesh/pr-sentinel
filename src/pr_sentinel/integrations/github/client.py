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
        # TODO: Implement this method.
        raise NotImplementedError
