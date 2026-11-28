# PR Sentinel

PR Sentinel is a Python project for reviewing GitHub pull requests with a reviewer agent and a separate verification pass. The package includes the project contracts, architecture documentation, a reviewer JSON boundary, bounded repository-reading tools, GitHub PR fetching and checkout, review orchestration, and SQLite result storage. The CLI, provider adapters, verifier, sandbox, and publishing methods are still skeletons; a live PR review cannot run yet.

## Setup

Use Python 3.11 or newer. From the repository root:

```sh
python -m venv .venv
```

Activate the virtual environment for your shell, then install the local package:

```sh
python -m pip install -e .
```

Run the test suite:

```sh
python -m unittest discover -s tests -v
```

The tests use a fake model provider and a temporary local Git repository; no API keys or external services are needed. The wiring tests are skipped until their application components are implemented.

`GitHubSource.fetch` reads PR metadata, the diff, and changed-file names from GitHub's API. Set `GITHUB_TOKEN` for private repositories or higher API limits. `checkout` uses the local `git` command and a temporary folder; Git must be on `PATH`, and private repositories need Git credentials configured separately.

## Project map

- [Code flow](docs/architecture/code-flow.md) explains the intended runtime path and component responsibilities.
- [Decisions](docs/architecture/decisions.md) records contract and implementation choices.
- [Reviewer prompt](src/pr_sentinel/agents/reviewer/prompt.md) contains the agent's instructions and JSON output schema.
- [Reviewer agent](src/pr_sentinel/agents/reviewer/agent.py) loads the prompt and validates model output into domain findings.

The package entry point is declared in [pyproject.toml](pyproject.toml), but its CLI implementation is pending.
