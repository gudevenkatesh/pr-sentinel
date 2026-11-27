# PR Sentinel

PR Sentinel is a Python project for reviewing GitHub pull requests with a reviewer agent and a separate verification pass. This initial check-in establishes the package structure, contracts, architecture documentation, and an implemented reviewer JSON boundary. The CLI, provider adapters, GitHub integration, sandbox, storage, and most orchestration methods are still skeletons; a live PR review cannot run yet.

## Setup

Use Python 3.11 or newer. From the repository root:

```sh
python -m venv .venv
```

Activate the virtual environment for your shell, then install the local package:

```sh
python -m pip install -e .
```

Run the implemented reviewer tests:

```sh
python -m unittest tests.unit.test_reviewer -v
```

The tests use a fake model provider; no API keys or external services are needed. The other wiring tests are skipped until their application components are implemented.

## Project map

- [Code flow](docs/architecture/code-flow.md) explains the intended runtime path and component responsibilities.
- [Decisions](docs/architecture/decisions.md) records contract and implementation choices.
- [Reviewer prompt](src/pr_sentinel/agents/reviewer/prompt.md) contains the agent's instructions and JSON output schema.
- [Reviewer agent](src/pr_sentinel/agents/reviewer/agent.py) loads the prompt and validates model output into domain findings.

The package entry point is declared in [pyproject.toml](pyproject.toml), but its CLI implementation is pending.
