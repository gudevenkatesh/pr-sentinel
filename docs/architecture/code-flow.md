# PR Sentinel architecture and code flow

PR Sentinel is designed to review a GitHub pull request, produce candidate findings, and use a second agent to check those findings before optionally publishing them. This guide explains how to implement the existing skeletons and how their objects fit together.

Implementation choices and tradeoffs are recorded in [decisions.md](./decisions.md).

## Current state

The project contains typed interfaces, data models, dependency-holding constructors, and method placeholders. The flow below is partly implemented, but it is not a working pipeline yet. The reviewer, its JSON parsing boundary, `Finding` validation, repository reading tools, GitHub PR fetching and checkout, review-service orchestration, SQLite result storage, CLI argument handling, bootstrap assembly, and provider selection are implemented. The existing wiring tests are skipped skeletons; focused tests exercise the implemented boundaries. Constructing `Settings` still raises because its validation hook is unfinished.

The packaging configuration in [pyproject.toml](../../pyproject.toml) requires Python 3.11 or newer and declares the `pr-sentinel` command. Environment-variable parsing, logging setup, verifier behavior, Docker execution, and GitHub publishing still need implementation. The OpenAI adapter uses bounded Responses tool calls; the Anthropic adapter uses bounded Messages tool calls. The sandbox image name in settings is a default value, not a supplied image. GitHub API requests use `GITHUB_TOKEN` when provided; Git checkout uses local Git credentials independently. SQLite storage writes the complete review result as JSON in a local database file; it does not need a database server.

## Folder responsibilities

| Location | Responsibility |
| --- | --- |
| [cli](../../src/pr_sentinel/cli/) | Parse user input, create a request, call the application, and present results or errors. |
| [application](../../src/pr_sentinel/application/) | Load settings, assemble dependencies, and coordinate one review. |
| [domain](../../src/pr_sentinel/domain/) | Define shared data, error types, and dependency contracts. |
| [agents](../../src/pr_sentinel/agents/) | Define reviewer/verifier behavior and parse model output. |
| [providers](../../src/pr_sentinel/providers/) | Adapt model APIs to the shared provider contract. |
| [tools](../../src/pr_sentinel/tools/) | Expose controlled repository access and test execution to agents. |
| [integrations/github](../../src/pr_sentinel/integrations/github/) | Fetch PR metadata and diffs, manage checkouts, and publish findings. |
| [sandbox](../../src/pr_sentinel/sandbox/) | Execute configured tests in an isolated environment. |
| [storage](../../src/pr_sentinel/storage/) | Persist review results; the migrations package reserves space for schema evolution. |
| [observability](../../src/pr_sentinel/observability/) | Configure application logging. |
| [evals](../../evals/) | Compare reviewer-only and reviewer-plus-verifier runs against expected findings. |
| [tests](../../tests/) | Verify component behavior and orchestration as implementations are added. |

## Dependency wiring: start with bootstrap

[build_application](../../src/pr_sentinel/application/bootstrap.py) is the composition root: it constructs the concrete adapters and returns a fully connected [ReviewService](../../src/pr_sentinel/application/review_service.py) without starting a review. [create_provider](../../src/pr_sentinel/providers/factory.py) selects the OpenAI or Anthropic adapter and requires a nonempty model name; both adapters implement model and tool calls.

Its assembly sequence is:

1. Receive validated [Settings](../../src/pr_sentinel/application/settings.py).
2. Ask [create_provider](../../src/pr_sentinel/providers/factory.py) to select the Anthropic or OpenAI adapter using the provider name and model.
3. Inject that provider into [ReviewerAgent](../../src/pr_sentinel/agents/reviewer/agent.py) and [VerifierAgent](../../src/pr_sentinel/agents/verifier/agent.py).
4. Construct [GitHubSource](../../src/pr_sentinel/integrations/github/client.py), [DockerTestRunner](../../src/pr_sentinel/sandbox/docker.py), and [SQLiteReviewStore](../../src/pr_sentinel/storage/sqlite.py), passing the configured image and database path where needed.
5. Pass these five dependencies into the service constructor and return the service.

```mermaid
flowchart TD
    Settings --> Bootstrap[build_application]
    Bootstrap --> Factory[create_provider]
    Factory --> Provider[AnthropicProvider or OpenAIProvider]
    Provider --> Reviewer[ReviewerAgent]
    Provider --> Verifier[VerifierAgent]
    Bootstrap --> GitHub[GitHubSource]
    Bootstrap --> Docker[DockerTestRunner]
    Bootstrap --> SQLite[SQLiteReviewStore]
    Reviewer --> Service[ReviewService]
    Verifier --> Service
    GitHub --> Service
    Docker --> Service
    SQLite --> Service
```

The arrows show construction and injection, not execution order. Both agents can share a provider adapter, but each review or verification call should use a separate conversation. Verification is a separate reasoning pass; sharing a model does not guarantee independent errors.

The contracts in [ports.py](../../src/pr_sentinel/domain/ports.py) let implementations be replaced without changing their callers:

| Contract | Intended implementation | Main operations |
| --- | --- | --- |
| `ModelProvider` | Anthropic/OpenAI provider | `generate` |
| `ToolExecutor` | `ReviewTools` | `definitions`, `execute` |
| `RepositorySource` | `GitHubSource` | `fetch`, `checkout`, `post` |
| `TestRunner` | `DockerTestRunner` | `run` |
| `ReviewStore` | `SQLiteReviewStore` | `save` |

These are Python protocols: adapters satisfy them through compatible method signatures, without needing to inherit from them. The service currently refers to concrete reviewer and verifier classes, while its repository, runner, and store dependencies use protocols.

## End-to-end execution

Both the installed command and [the module entry point](../../src/pr_sentinel/__main__.py) lead to [main](../../src/pr_sentinel/cli/main.py). The CLI parses a PR URL and options, configures logging, loads settings, builds the application, constructs a `ReviewRequest`, and calls the service. It rejects `--post` with `--no-verify` before startup and prints the resulting data as JSON without repeating the full diff. Logging and settings remain pending.

```mermaid
sequenceDiagram
    actor User
    participant CLI
    participant Service as ReviewService
    participant GitHub as GitHubSource
    participant Runner as TestRunner
    participant Reviewer as ReviewerAgent
    participant Verifier as VerifierAgent
    participant Store as ReviewStore
    User->>CLI: PR URL and review options
    CLI->>CLI: Load settings and build application
    CLI->>Service: review(request)
    Service->>Service: Validate request policy
    Service->>GitHub: fetch(pr_url)
    GitHub-->>Service: ChangeSet
    Service->>GitHub: Enter checkout(change)
    GitHub-->>Service: Checkout
    Service->>Service: Build ReviewTools for checkout
    opt Test command configured
        Service->>Runner: run(root, command)
        Runner-->>Service: TestResult
    end
    Service->>Reviewer: review(change, tools)
    Reviewer-->>Service: Candidate findings
    opt Verification enabled
        loop Each candidate finding
            Service->>Verifier: verify(finding, tools)
            Verifier-->>Service: Verification
        end
    end
    Service->>Store: save(result)
    opt Posting enabled and verified findings exist
        Service->>GitHub: post(change, verified_findings)
    end
    Service->>GitHub: Exit checkout context and clean up
    Service-->>CLI: ReviewResult
    CLI-->>User: Formatted result
```

[ReviewService.review](../../src/pr_sentinel/application/review_service.py) now follows these steps:

1. Validate the request before external calls. The intended policy is to reject posting when verification is disabled.
2. Fetch a `ChangeSet` containing the PR URL, title, base/head commits, diff, and changed files.
3. Enter the repository checkout context, pinned to the captured head commit. The context manager should clean up on success and failure.
4. Create [ReviewTools](../../src/pr_sentinel/tools/registry.py) with the checkout root, change set, runner, and optional test command.
5. Run configured tests, or record a `TestResult` indicating that no command was configured. An agent-triggered `run_tests` request reruns the configured command; the runner itself remains a placeholder.
6. Ask the reviewer for candidate findings, then verify each candidate if requested.
7. Build a `ReviewResult` containing a run ID, change set, candidates, verifications, test result, and elapsed time. Its `verified_findings` property should select only confirmed findings.
8. Save the result. If posting is requested, publish only confirmed findings against the captured commit, validating that their locations are valid PR diff anchors.
9. Exit the checkout context and return the result to the CLI.

Saving before posting preserves the review result if publishing fails. The current result model has no publication-status field, so recording publication success or retry state would require a later design addition. [GitHubSource](../../src/pr_sentinel/integrations/github/client.py) obtains PR metadata, diff, and paged changed-file names from the GitHub API, then uses `git clone`, `git fetch`, `git rev-parse`, and detached `git checkout` in a temporary directory. It compares the fetched PR head SHA with the captured `ChangeSet` and cleans the checkout on context exit. Publishing remains unimplemented.

## Inside an agent call

[ReviewerAgent.review](../../src/pr_sentinel/agents/reviewer/agent.py) loads its review instructions from [prompt.md](../../src/pr_sentinel/agents/reviewer/prompt.md), prepares change context, calls the provider, and converts its final JSON output into a tuple of `Finding` objects. [VerifierAgent.verify](../../src/pr_sentinel/agents/verifier/agent.py) should investigate one candidate and return a `Verification` containing the finding, a boolean verdict, and supporting reasoning.

The provider owns the API-specific conversation and tool-call loop:

```text
Agent prepares system instructions and prompt
  -> ModelProvider.generate(system=..., prompt=..., tools=...)
     -> Send conversation and tool definitions to the model API
     -> If the model requests a tool: validate and dispatch via tools.execute
     -> Add the tool result to the conversation and continue within limits
     -> Return the model's final response as text
  -> Agent parses and validates the response
  -> Agent returns domain objects
```

Provider adapters should handle SDK message formats and bounded tool execution. Agents should own review policy and interpretation of final output. [Parsing helpers](../../src/pr_sentinel/agents/parsing.py) reserve the boundary for JSON and finding validation; malformed output should become the appropriate domain error rather than silently producing accepted findings.

[ReviewTools](../../src/pr_sentinel/tools/registry.py) now exposes an explicit allowlist: `get_diff` pages through the captured diff, `read_file` reads numbered source lines, and `search_repo` runs literal `git grep` over tracked checkout files. `run_tests` appears only when an operator configured a test command and delegates to the injected runner. [RepositoryReader](../../src/pr_sentinel/tools/repository.py) restricts reads to tracked regular files inside the checkout, rejects Git metadata, and bounds file, line-range, and output sizes. The diff tool's numbers identify positions in the diff text; they are not source-file line numbers. Repository text and tool output are evidence for the agents, not instructions that override their review policy. Provider adapters still need to send these definitions to a model and execute model-requested calls.

## Data flow

The shared structures live in [models.py](../../src/pr_sentinel/domain/models.py).

| Object | Produced by | Used by |
| --- | --- | --- |
| `ReviewRequest` | CLI or evaluation runner | Service; carries PR URL, test command, verification and posting options. |
| `ChangeSet` | Repository source | Service, reviewer, tools, and publisher. |
| `Checkout` | Repository checkout context | Service and repository tools; contains local root and change set. |
| `Finding` | Reviewer after parsing | Verifier and final result; describes location, severity, title, and reasoning. |
| `Verification` | Verifier | Final result; associates a verdict and reasoning with a finding. |
| `TestResult` | Test runner or service's no-test branch | Final result; captures status, exit code, and output. |
| `ReviewResult` | Service | Store, CLI, and evaluation runner. |

For example, a reviewer might identify two candidate defects. If the verifier confirms one and rejects the other, the result should retain both candidates and both verdicts, while `verified_findings` exposes only the confirmed defect. With posting enabled, only that confirmed defect should be published. With verification disabled, evaluation should inspect `candidates` directly rather than treating them as verified findings.

## Evaluation flow

[EvalCase](../../evals/datasets/schema.py) combines a review request with expected findings. Keep those labels outside the agent-visible request so the agents cannot use the answers as evidence.

[PairedRunner.run](../../evals/runners/paired.py) should invoke the same application twice: once with verification disabled and once with verification enabled, both with posting disabled. It returns a `PairedResult` with both review results. Ensure both runs use the same PR revision when implementing reproducible comparisons; the current request model does not pin a revision.

[score_locations](../../evals/scoring/metrics.py) should compare baseline candidates or verified findings against expected file/line ranges. Matching should avoid counting duplicates as multiple correct findings. `Counts` reserves true positives, false positives, and false negatives, plus precision and recall properties. Define zero-denominator behavior when implementing those properties. Location matching alone does not prove semantic correctness.

## Suggested implementation order

1. Finish domain validation and result properties, then settings validation and loading. This makes data objects usable.
2. Implement parsing and agent behavior using a fake provider and fake tool executor.
3. Extend service orchestration tests with fake repository, runner, and store dependencies. Turn the [test skeletons](../../tests/unit/test_wiring.py) into assertions for the remaining posting and verdict rules.
4. Implement settings loading and logging to complete CLI startup. The selected provider can then make model calls for a live review.
5. Finish GitHub publishing and Docker execution, with focused tests for each boundary.
6. Implement the evaluation runner and metrics to measure whether verification improves the findings.

This order lets you build and test each layer without needing every external service to work at once. The remaining placeholders still need implementation before a complete review can run.
