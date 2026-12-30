# PR Sentinel

PR Sentinel reviews GitHub pull requests with two LLM agents. A **reviewer** reads the change and reports possible bugs, then a separate **verifier** checks each report against the code. It works with OpenAI and Anthropic models and is a working prototype.

```text
GitHub PR → temporary checkout → reviewer → verifier → SQLite + JSON output
                                                     → PR comments (only with --post)
```

- The agents read code only through bounded tools: `get_diff`, `read_file`, and `search_repo`.
- PR content is treated as untrusted, and model output is validated before use.
- Nothing is posted to GitHub unless you pass `--post`, which also requires verification.

## Evaluation results

The agents are tested on five saved public PRs: three with an expected bug, one clean change, and one false claim that the verifier should reject. These are the results of two identical runs with `gpt-5.6-luna`:

| Measure | Run 1 | Run 2 |
| --- | --- | --- |
| Expected bugs found, by file and line | 1 of 3 | 2 of 3 |
| Expected bugs found, with the right explanation | 0 of 3 | 2 of 3 |
| False alarms on the clean change | 0 | 0 |
| False claim rejected by the verifier | Yes | Yes |

- Results vary between identical runs, so one run cannot show that a change helped.
- The verifier confirmed every reviewer finding, including one that described the wrong bug. It has not yet been shown to improve results.
- Five cases are too few for an accuracy rate, and two of the labels are provisional.

See the [decision log](docs/architecture/decisions.md) for details and the plan to reach about 30 cases, and the [dataset guide](evals/datasets/public_pr_cases/README.md) for the cases.

## Setup

You need Python 3.11 or newer and Git on `PATH`. From the repository root:

```sh
python -m venv .venv
```

Activate the environment for your shell, then install the package:

```sh
python -m pip install -e .
```

Copy `.env.example` to `.env` and add the API key for your provider. Git ignores `.env`; never put real keys in `.env.example` or `config.toml`. Variables already set in the shell take precedence.

| Variable | When it is needed |
| --- | --- |
| `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` | Always, for the selected provider |
| `GITHUB_TOKEN` | Private repositories, `--post`, or higher API limits |

Private repositories also need Git credentials configured separately.

Choose the provider and model in [config.toml](config.toml), or override them with `PR_SENTINEL_PROVIDER`, `PR_SENTINEL_MODEL`, `PR_SENTINEL_DATABASE`, and `PR_SENTINEL_SANDBOX_IMAGE`.

## Review a pull request

```sh
python -m pr_sentinel https://github.com/OWNER/REPO/pull/123
```

| Option | Effect |
| --- | --- |
| `--no-verify` | Skip the verifier |
| `--post` | Publish verified findings as PR comments |
| `--verbose` | Show debug logs |

The result is printed as JSON. Runs use paid model APIs. Files are written under `var/`, relative to the current directory:

- `var/traces.sqlite3`: completed reviews
- `var/logs/pr_sentinel_YYYY-MM-DD.log`: one log file per day

## Run the evaluation

```sh
python -m evals.run_evals
```

| Option | Effect |
| --- | --- |
| `--case CASE_ID` | Run one case; repeat the option for several |
| `--no-verify` | Evaluate the reviewer alone |
| `--repeat N` | Run each case N times to measure variation |

This also calls the paid model. Detailed reports are saved in `var/evals/`. Scores match findings by file and line only, so read the explanations before trusting them.

## Run the tests

```sh
python -m unittest discover -s tests -v
```

The tests use fake model providers and need no API keys.

## Known limitations

- Running a PR's tests is not implemented; `--test-command` fails.
- Large PRs can exceed the limits on model responses and tool calls.
- If one verification fails, the whole review fails and is not saved.
- Posting to GitHub has been tested only with mocked requests.

## Project map

- [src/pr_sentinel/application/review_service.py](src/pr_sentinel/application/review_service.py): the review flow, and the best place to start reading
- [Reviewer](src/pr_sentinel/agents/reviewer/prompt.md) and [verifier](src/pr_sentinel/agents/verifier/prompt.md) prompts
- [evals/](evals/): saved cases, runner, and scoring
- [Architecture guide](docs/architecture/code-flow.md): component responsibilities; some status notes are out of date
- [Decision log](docs/architecture/decisions.md): design choices, trade-offs, and results
