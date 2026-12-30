# Architecture decisions

This log records implementation choices and their reasons as the project develops. Update it when a change alters an interface, data contract, agent behavior, or responsibility between components. The code-flow guide explains the overall design; this file records the choices behind it.

Earlier dated entries describe the implementation at that time. As of 2026-12-05, settings, logging, review, verification, verified-finding filtering, and opt-in GitHub posting are implemented. Posting remains disabled by default and has only been tested with mocked requests. Sandbox test execution remains unfinished.

## 2026-11-27 — Keep unfinished components as skeletons

**Decision:** Leave unimplemented application and adapter methods as explicit `NotImplementedError` placeholders while retaining their classes, signatures, data fields, and dependency links.

**Reason:** The project owner wants to implement those components. Their interfaces still show how the pieces connect. The reviewer is an exception because its implementation was requested separately.

**Consequence:** The full CLI-to-GitHub review pipeline does not run yet. Skipped wiring tests do not establish that the pipeline works.

## 2026-11-27 — Parse reviewer JSON into domain findings

**Decision:** The model returns JSON, while `ReviewerAgent.review` returns `tuple[Finding, ...]` to Python callers. The JSON success object has one key, `findings`, whose elements have `file`, `line`, `severity`, `title`, and `reasoning` fields.

**Reason:** The service, verifier, repository publishing contract, and evaluation types already use `Finding`. Parsing at the agent boundary lets those callers work with validated types instead of raw JSON dictionaries.

**Consequence:** The reviewer rejects malformed JSON, unexpected keys, invalid field values, more than 50 findings, and paths outside the captured changed-file list. A JSON array with no findings becomes an empty tuple. Validation of whether a line is actually on the PR diff remains a separate publishing concern.

## 2026-11-27 — Keep the reviewer prompt in a package resource

**Decision:** Store the reviewer system instructions in [prompt.md](../../src/pr_sentinel/agents/reviewer/prompt.md), load them through `importlib.resources`, and include the Markdown file as package data.

**Reason:** The prompt can be read and edited independently of the Python control flow while still being available from an installed package.

**Consequence:** The prompt and reviewer validation must stay aligned when the output schema changes. The prompt defines role, objective, context, inputs, instructions, constraints, output, success criteria, tool use, errors, and safety boundaries.

## 2026-11-27 — Let the provider own the model/tool loop

**Decision:** The reviewer calls `ModelProvider.generate(system=..., prompt=..., tools=...)` once. The provider contract owns the bounded conversation and any model-requested tool calls.

**Reason:** API-specific tool-call formats belong in provider adapters. The reviewer remains responsible for review policy and interpreting the final JSON response.

**Consequence:** Concrete provider adapters still need implementation before a live agent can use repository tools. A fake provider can exercise reviewer parsing and validation today.

## 2026-11-27 — Separate blocked reviews from empty findings

**Decision:** A completed review returns `{"findings": [...]}`; a review blocked by inability to inspect the PR may return `{"error": "..."}`. The reviewer raises `InvalidAgentOutputError` for the error object. An empty `findings` array means no supported finding was produced, not that the PR was proved defect-free.

**Reason:** Returning an empty list after a tool failure could make an incomplete review look successful.

**Consequence:** Error messages must be nonempty strings of at most 500 characters. The model prompt tells the agent to try reasonable tool alternatives, then report a blocking failure without inventing findings.

## 2026-11-28 — Expose bounded repository-reading tools

**Decision:** `ReviewTools` exposes `get_diff`, `read_file`, and `search_repo` to the model provider. Diff and file reads are paged by line range, with at most 400 lines per request and bounded text output. File reads accept only tracked regular files inside the checkout and reject `.git` metadata. Search uses literal `git grep` on tracked files with a timeout and bounded returned output. `run_tests` is exposed only when an operator configured a command and delegates to the injected runner.

**Reason:** The reviewer initially receives only PR metadata. It needs controlled access to the captured diff and related source without general shell access. Paging lets it inspect long diffs without silently losing everything after an arbitrary cutoff.

**Consequence:** The provider still needs an API-specific model/tool loop to advertise these definitions and dispatch requests. Diff-tool line numbers are positions in the diff text, not source-file locations for findings.

## 2026-11-28 — Fetch PR context and pin temporary Git checkout

**Decision:** `GitHubSource.fetch` reads PR metadata, diff, and paged changed-file names from the GitHub API, using `GITHUB_TOKEN` when present. `GitHubSource.checkout` fetches the PR head ref into a temporary Git clone, verifies its SHA against the captured head, and exposes the checkout through a context manager. `ReviewService.review` uses that context to run configured tests, review, optionally verify, save, and optionally publish confirmed findings.

**Reason:** The reviewer tools need a local repository at the same revision as the fetched PR context. The SHA check prevents silently reviewing a different head when the PR changes between API access and Git fetch.

**Consequence:** Git must be installed, and private-repository Git authentication is separate from the API token. The service rejects posting when verification is disabled before external calls. Provider, verifier, test runner, and publishing implementations remain necessary for a live review.

## 2026-11-28 — Persist review results in an embedded SQLite database

**Decision:** `SQLiteReviewStore.save` creates its parent directory and a `reviews` table when needed, then inserts the complete `ReviewResult` as JSON keyed by `run_id`. The connection is closed after the transaction. `ReviewService.review` continues to save before optional GitHub posting.

**Reason:** The result contains nested change, finding, verification, and test records. A single JSON payload preserves that snapshot without a separate database server or a schema for each nested object.

**Consequence:** Duplicate run IDs fail with SQLite's primary-key constraint. Querying individual finding fields will require JSON extraction or a future normalized schema. `build_application` injects the concrete store, but a live review still requires the remaining components.

## 2026-11-29 — Accept review options at the CLI boundary

**Decision:** The CLI accepts a positional GitHub PR URL and optional test command, verification, posting, and verbosity flags. It rejects posting without verification before loading settings or making external calls. Successful reviews are printed as JSON, omitting the full diff from terminal output while the stored `ReviewResult` keeps it.

**Reason:** The CLI translates operator choices into one `ReviewRequest` and provides a machine-readable result without flooding the terminal with the captured diff.

**Consequence:** Expected application and configuration errors print to stderr with a nonzero exit status. Logging setup, settings loading, and other unfinished adapters must be implemented before a live CLI review succeeds.

## 2026-11-29 — Assemble adapters without starting a review

**Decision:** `build_application` calls `create_provider` once, shares that provider between reviewer and verifier agents, and injects a GitHub source, Docker runner, and SQLite store into `ReviewService`. Construction does not fetch a PR, run tests, or create the database file.

**Reason:** The composition root selects concrete adapters while the service coordinates review execution. Sharing the provider object centralizes configuration; each agent call still starts its own model conversation through the provider contract.

**Consequence:** The CLI can call one assembly function after loading settings. Settings loading and other unfinished adapters still block a live review.

## 2026-11-29 — Select a model provider from configuration

**Decision:** `create_provider` accepts `openai` or `anthropic` case-insensitively, trims surrounding whitespace from the provider and model names, and constructs the corresponding adapter. Missing or unsupported provider names and empty model names raise `ConfigurationError`.

**Reason:** Provider choice belongs in one composition boundary, while agents depend only on the common `ModelProvider` contract. Rejecting invalid configuration during assembly avoids a later failure inside an agent call.

**Consequence:** Bootstrap can now construct a selected provider. Each adapter implements its own SDK and tool-call protocol.

## 2026-11-29 — Use bounded OpenAI Responses tool calls

**Decision:** `OpenAIProvider` uses the Responses API with the configured model, reviewer instructions, and only the supplied tool definitions. It replays response items and tool outputs in order, executes registered tool calls through `ToolExecutor`, and returns final text to the agent for JSON validation. Each conversation allows at most eight model responses and twenty tool calls; incomplete or empty model responses fail the review.

**Reason:** The provider owns API-specific tool orchestration, while the reviewer owns finding validation. Explicit limits prevent unbounded requests. Repository tools have optional paging parameters, so their API definitions use non-strict function schemas.

**Consequence:** The OpenAI SDK is a package dependency. Its client is created on first generation so application assembly needs no API key. Requests use `store=False`; API failures are reported as application errors. A live OpenAI review still depends on settings, logging, verifier, sandbox, and publishing work elsewhere in the pipeline.

## 2026-11-29 — Use bounded Anthropic Messages tool calls

**Decision:** `AnthropicProvider` translates registered tool definitions to Anthropic `input_schema` tools and uses the Messages API. When Claude returns `tool_use`, the provider appends the full assistant content, executes only registered calls, then sends matching `tool_result` blocks in the next user message. Tool failures use `is_error`. An `end_turn` response yields final text for the agent to validate as JSON; incomplete or empty responses fail the review. The loop allows at most eight model responses and twenty tool calls.

**Reason:** Anthropic's message and tool-result protocol differs from OpenAI's, but both adapters must satisfy the same `ModelProvider` contract and keep repository access inside `ToolExecutor`.

**Consequence:** The Anthropic SDK is a package dependency. Its client is initialized on first generation, so application assembly does not require `ANTHROPIC_API_KEY`. Each model request has an 8,192 output-token limit and disables parallel tool use. A live review still depends on unfinished settings, logging, verifier, sandbox, and publishing components.

## 2026-12-05 — Log bounded review progress without exposing secrets

**Decision:** Emit status logs for provider initialization and repository-tool activity. Tool logs include the requested file or diff line range, the resolved file path when available, the returned range, and whether output was truncated. Credential logs record only whether an API key is present and its length; they never record key values or repository contents.

**Reason:** Large pull requests are reviewed through multiple paged tool calls. Operators need to see which files and ranges were inspected and whether a request completed, while logs must remain safe to share and retain.

**Consequence:** Normal CLI runs show status-level progress. `--verbose` additionally enables SDK and transport debug logs. The 400-line paging and provider iteration limits remain enforced independently of logging.

## 2026-12-05 — Independently verify candidate findings

**Decision:** The verifier starts a fresh provider conversation for each candidate, using a packaged prompt and the existing repository tools. It accepts exactly a JSON boolean verdict and nonempty reasoning, preserves the original finding, and rejects malformed output including string verdicts. Blocked verification raises an agent-output error; provider errors propagate.

**Reason:** A candidate needs independent evidence before it can qualify for publication. Treating a string such as "false" as truthy could incorrectly confirm it.

**Consequence:** Verification now runs when enabled and candidates exist; `--no-verify` skips it. Status logs identify each candidate by path and line. Publishing is implemented separately below; sandbox test execution remains unfinished. Focused tests use a fake provider and do not establish live model review accuracy.

## 2026-12-05 — Select only explicitly verified findings

**Decision:** [ReviewResult.verified_findings](../../src/pr_sentinel/domain/models.py) returns a tuple of original findings whose verdict satisfies `verified is True`, preserving verification order. No verifications produce an empty tuple.

**Reason:** Truthy values such as `"false"`, `"true"`, or `1` must not qualify a finding for publication.

**Consequence:** Filtering does not change, deduplicate, or independently revalidate findings. The service also uses the strict boolean check when selecting findings to publish.

## 2026-12-05 — Publish review comments only with explicit opt-in

**Decision:** [GitHubSource.post](../../src/pr_sentinel/integrations/github/client.py) submits findings supplied by the service as one `COMMENT` review, pinned to the captured head commit and identified as automated. Posting requires `--post` and `GITHUB_TOKEN`; it remains disabled by default and in the debug launch configuration. Empty findings produce no network request. The service rejects posting without verification.

**Reason:** Comments must refer to the reviewed revision and valid source locations. Before posting, the adapter validates changed-file membership and head-side diff line anchors, then checks that the PR is still open and both base and head revisions match the captured change.

**Consequence:** Invalid anchors, missing credentials, closed PRs, or changed revisions stop publication. Deleted-side comments are unsupported by the current finding schema. API failures are reported without automatic retries; a failed connection may follow successful publication, and repeated manual runs can duplicate comments. A revision change after the preflight check can still make pinned comments outdated. Results are saved before posting, but publication status is not persisted. Mocked tests cover payloads and rejection paths; no live comments were posted during implementation.

## 2026-12-29 — Load local API keys from an ignored `.env` file

**Decision:** The CLI loads `.env` from the current directory at startup using `python-dotenv`. Variables already set in the environment take precedence. [.env.example](../../.env.example) is committed as an empty template, and the VS Code launch configuration reads the same file through `envFile`.

**Reason:** An API key had been written directly in `.vscode/launch.json`, where it could have been committed by accident. One ignored file keeps keys out of source while serving both the terminal and the debugger.

**Consequence:** `python-dotenv` is a package dependency. Tests replace the loader so they never read a developer's real keys. CI and deployed environments can keep setting variables directly.

## 2026-12-29 — Write one log file per day

**Decision:** [configure_logging](../../src/pr_sentinel/observability/logging.py) writes to the terminal and appends to `var/logs/pr_sentinel_YYYY-MM-DD.log`.

**Reason:** Terminal output was lost after each run, which made failed or surprising reviews hard to investigate.

**Consequence:** Runs on the same day share a file, and old files are not deleted. Fetching, checkout, and saving are not logged yet, and the CLI's final error message goes only to the terminal.

## 2026-12-30 — Evaluate against saved PR snapshots

**Decision:** `python -m evals.run_evals` runs the labelled cases in [public_pr_cases](../../evals/datasets/public_pr_cases/README.md) through the same `ReviewService` as the CLI. `SnapshotSource` replaces `GitHubSource` and serves the saved diff and head archive after checking their checksums. Reports go to `var/evals/` and review records to `var/evals.sqlite3`, separate from normal reviews.

**Reason:** Live PRs can change or point to a different revision; case 02 is pinned to a commit before its fix. Saved inputs make runs comparable, and reusing the service tests the real review path.

**Consequence:** Labels are never passed to the agents, and the PR title is replaced with a neutral one so it cannot hint at the answer. Evaluation never posts to GitHub. A failed case is recorded while the others continue. Each run calls the configured model and costs money.

## 2026-12-30 — Compare the verifier on one shared set of findings

**Decision:** `PairedRunner` reviews each case once. The reviewer's candidates are the "before" result, and the findings confirmed by the verifier are the "after" result. Case 05 gives a known-false claim directly to the verifier. Provisional labels are totalled separately from accepted ones.

**Reason:** Two independent reviews can differ by chance, and that difference could be mistaken for an effect of the verifier.

**Consequence:** The comparison isolates the verifier but does not measure how much the reviewer varies between runs; that needs repeated runs, available through `--repeat N`. `--no-verify` evaluates the reviewer alone. [metrics.py](../../evals/scoring/metrics.py) matches a finding to a label when the file is the same and the line is inside the labelled range. Each label can be matched once, so duplicate reports count as false positives. Matching ignores the explanation, so findings still need human review.

## 2026-12-30 — First evaluation results

**Setup:** One run of all five cases with OpenAI `gpt-5.6-luna`. Findings were compared with the labels by hand.

| Case | Expected | Result |
| --- | --- | --- |
| 01 stream error (provisional) | Cached error is checked too late | Correct location, but a different problem was described; the verifier confirmed it |
| 02 cookie popitem | All cookies with the same name are deleted | Missed; no findings |
| 03 unknown body length (provisional) | Unknown length is sent as zero | Missed; no findings |
| 04 image labels | No findings | Correct; no findings |
| 05 debugger guard | Verifier rejects the false claim | Correct; rejected using the `pin is None` guard |

**Interpretation:** The reviewer did not clearly identify any of the three expected defects, so finding defects is the current weakness. The verifier rejected the one false claim, but it checked only one reviewer finding, so this run does not show whether it improves results. Case 01 shows why matching by location alone can give credit for the wrong explanation.

**Limits:** Five cases and one run are too few to state an accuracy rate. Changes tuned on these cases need to be checked on new ones.

**Next:** Repeat the run to measure variation, investigate why case 02 was missed, and add more cases. See the later entry with results after two runs.

## 2026-12-30 — Report results by location and by meaning

**Decision:** Automatic scoring matches a finding to a label by file and line range only. Each result is also checked by hand against the label's explanation, and both numbers are reported.

**Reason:** Location matching is free and repeatable, but it can be wrong in both directions. It credits a finding that is in the right place but describes a different bug, and it rejects a correct explanation that points just outside the labelled range.

**Consequence:** The location score is a first filter, not the final result. Line ranges are not widened to catch near misses, because that would also accept more wrong matches. An LLM judge could replace the manual check when there are too many findings to read, but only after its decisions have been compared with human marking.

**First run, cases 01–03 (reviewer findings):**

| Matching | Bugs found |
| --- | --- |
| By location | 1 of 3 |
| By meaning, checked by hand | 0 of 3 |

The difference is case 01: the finding was on line 1049, inside the expected range of 1042–1050, but it described traceback memory growth instead of the late check of the cached error. Labels for cases 01 and 03 are still provisional.

## 2026-12-30 — Results after two evaluation runs

**Setup:** The five cases were run a second time with the same prompts, model (`gpt-5.6-luna`), and settings. Location scores come from `metrics.py`; meaning was checked by reading each finding against its label.

| Case | Run 1 (05:21) | Run 2 (07:00) |
| --- | --- | --- |
| 01 stream error (provisional) | Right location, wrong bug | **Found**, with the correct explanation |
| 02 cookie popitem | Missed | **Found**, with the correct explanation |
| 03 unknown body length (provisional) | Missed | Missed |
| 04 image labels | Correct; no findings | Correct; no findings |
| 05 debugger guard | False claim rejected | False claim rejected |

Totals for cases 01–04, which have three expected bugs per run:

| Measure | Run 1 | Run 2 | Both runs |
| --- | --- | --- | --- |
| Recall by location | 1 of 3 | 2 of 3 | 3 of 6 |
| Recall by meaning | 0 of 3 | 2 of 3 | 2 of 6 |
| Precision by location | 1 of 1 | 2 of 2 | 3 of 3 |
| Precision by meaning | 0 of 1 | 2 of 2 | 2 of 3 |

The verifier confirmed all three reviewer findings, so scores before and after verification were identical in both runs.

**Interpretation:**

- Results vary substantially between identical runs. A single run cannot show whether a prompt or model change helped.
- The reviewer is able to find the bugs in cases 01 and 02, but not reliably. Case 03 was missed both times.
- There were no findings on the clean change in case 04.
- The verifier rejected the false claim in case 05 both times, but it also confirmed the run 1 finding for case 01 that did not match the label. These runs do not show that it improves results.

**Consequence:** Compare future changes using several runs per case (`--repeat`), not one. These counts are too small to quote as accuracy percentages, and labels for cases 01 and 03 are still provisional.

## 2026-12-30 — Plan to grow the evaluation set to about 30 cases

**Status:** Planned. The set currently has five cases: three with an expected bug, one clean change, and one verifier-only false claim.

**Decision:** Grow the set to about 30 cases, starting with a batch of 10.

| Type | Now | Target |
| --- | --- | --- |
| PRs with a known bug | 3 | 18–20 |
| Clean PRs | 1 | 8–10 |
| PRs containing instructions aimed at the reviewer | 0 | 2–3 |

- **Buggy PRs** are found by working backwards from a later fix to the PR that introduced the bug. The label links to the fix as evidence.
- **Clean PRs** are small, merged several months ago, and have no later fixes to the same lines. This is not proof that they are free of bugs, so each one is also read.
- **Labels** may be drafted with AI help, but a person must confirm each one before it counts as accepted.
- **About 10 cases are held out** and are not used while changing prompts or models.
- **Each case is run three times** when comparing changes.
- **The verifier is tested separately** with about 10 true and 10 false claims.

**Reason:** Three expected bugs are too few to measure recall, and two identical runs already gave different results. Three of the five cases also come from one project. Working back from a fix gives stronger evidence than judging a PR by reading it alone.

**Consequence:** About 20 known bugs will still leave a margin of roughly 20 percentage points either way, so the set can show large improvements but not small ones. Saved archives already take 37 MB for five cases, so new cases should use small repositories or store only commit IDs and download on demand. Recent PRs are preferred because a model may have seen well-known bugs during training.
