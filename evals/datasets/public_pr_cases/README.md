# Five public PR evaluation cases

These are real public PR revisions, selected for five review patterns. They are a
starter dataset, not a fully human-adjudicated benchmark. Labels have explicit
validation statuses. Do not include provisional cases in headline accuracy scores
until a human accepts their labels.

| Case | Public PR | Pattern | Expected behavior |
| --- | --- | --- | --- |
| [01](01-stream-error/metadata.json) | [Requests #7415](https://github.com/psf/requests/pull/7415) | Clear error-handling bug candidate | Flag the cached-error check occurring after another source read. Provisional label. |
| [02](02-cookie-popitem/metadata.json) | [Requests #7513](https://github.com/psf/requests/pull/7513) | Logic/data-loss bug | Flag deletion of all same-name cookies. **Pinned to the first PR commit**, before the fix. |
| [03](03-unknown-body-length/metadata.json) | [Requests #7217](https://github.com/psf/requests/pull/7217) | Cross-file bug | Trace unknown length from utils through models to adapter framing. Provisional label. |
| [04](04-image-labels/metadata.json) | [moqx #1110](https://github.com/openmoq/moqx/pull/1110) | Clean change | No actionable finding expected for image metadata updates. Diff inspected; image build not run. |
| [05](05-debugger-guard/metadata.json) | [Werkzeug #3020](https://github.com/pallets/werkzeug/pull/3020) | Misleading candidate protected by a guard | Reject the claim that lockout blocks PIN-disabled debugging; `pin is None` returns first. |

All selected changes touch at most three files. The three positive cases concern
defects in the selected proposed code, not merely bugs that a PR claims to fix.
For case 05, the negative label is scoped to the specified claim, not proof that
the entire change is defect-free. Evaluate that case as a verifier rejection test;
an unrelated valid finding must be adjudicated separately.

## Preserved inputs

Each directory contains:

- `metadata.json`: repository, PR URL, exact base/head SHAs and category.
- `base.tar.gz` and `head.tar.gz`: GitHub source archives at those exact commits.
- `change.diff`: GitHub compare diff for the exact `base...head` pair.
- `labels.json`: expected findings and evidence status, kept outside agent input.
- `checksums.json`: SHA-256 hashes of the saved inputs and labels.

Source archives preserve tracked content, not Git history, submodule contents, or
Git LFS object payloads. Preserve the included upstream licenses. To use the current
repository reader, restore head sources into a local Git repository and track them;
the current CLI and EvalCase schema do not yet load these offline snapshots.
Using the live PR URL will not guarantee the pinned revision, especially case 02.
Do not post findings from these historical evaluation snapshots.

## Label evidence

Run `validate_evidence.py` with the project's Python interpreter. It extracts only
the relevant functions with the standard-library AST module and exercises them
with controlled objects. It does not import complete upstream packages or execute
their test suites. Case 02's jar is a model of documented deletion semantics, with
independent corroboration from the PR's corrective commit
[`6aa9444`](https://github.com/psf/requests/commit/6aa944469926f4eba9c4f535b7fe4039370ceef3).
Case 03 checks framing headers, not a live HTTP upload. Case 04 is manually inspected.
`evidence.json` records the focused execution results.

The model must see source and diff only. Labels, this guide, and validation evidence
must not be sent as review context. Match findings by defect meaning as well as
location; location-only scoring can credit the wrong explanation.

For verifier comparisons, generate candidates once and compare that same candidate
set before and after verification. Independent reviewer runs also measure sampling
variation, which should not be attributed solely to verification.
