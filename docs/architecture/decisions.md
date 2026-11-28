# Architecture decisions

This log records implementation choices and their reasons as the project develops. Update it when a change alters an interface, data contract, agent behavior, or responsibility between components. The code-flow guide explains the overall design; this file records the choices behind it.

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

**Consequence:** Duplicate run IDs fail with SQLite's primary-key constraint. Querying individual finding fields will require JSON extraction or a future normalized schema. `build_application` still needs to inject the concrete store before the full application can use it.
