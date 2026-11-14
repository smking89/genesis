# Koba Genesis CI

The hosted workflow is
[`.github/workflows/koba-genesis-ci.yml`](../.github/workflows/koba-genesis-ci.yml).
It runs on pushes to `main` and on pull requests.

## Required check

Configure branch protection to require the **`CI required`** job, not the
individual matrix jobs. That aggregator verifies actionlint, Python 3.11 and
3.13, panel JavaScript, service smoke, and the executor tests.

The workflow detects documentation-only changes by diffing the push or pull
request. For those changes, the heavy jobs are intentionally skipped and
`CI required` passes. A change to code, scripts, workflows, or configuration
runs the full set.

## Coverage

Python 3.13 enforces an 80% line-coverage floor and uploads:

- `coverage-3.13` — machine-readable XML
- `coverage-html-3.13` — browsable HTML

The same job posts or updates a single pull-request comment with the test and
coverage summary. Fork and Dependabot pull requests skip the comment because
their token is intentionally read-only, but still upload the artifacts.

## Actionlint

Actionlint is pinned to the `rhysd/actionlint` image digest in the workflow.
The weekly `actionlint-digest` workflow compares that digest with the current
`1.7.12` tag and opens an issue when an update is available. The digest must be
updated deliberately; do not replace it with a floating tag.

The repository's self-hosted runner labels are declared in
`.github/actionlint.yaml`.

## Executor results

The executor harness writes its existing `PASS`/`FAIL` log. A small converter
turns that log into `executor-tests.xml`; both files are uploaded as the
`executor-tests` artifact. The executor command remains the source of truth for
the job's pass/fail status.

## Real client

The real-client workflow is manual-only because it needs a dedicated Steam/Rust
runner. See [`koba-real-client-ci.md`](koba-real-client-ci.md).

Temporary verification note for the docs-only CI path.
