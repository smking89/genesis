#!/usr/bin/env python3
"""Build the Markdown summary posted on Genesis pull requests."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from xml.etree import ElementTree

MARKER = "<!-- koba-genesis-ci -->"


def _junit_counts(path: Path) -> dict[str, int] | None:
    if not path.exists():
        return None
    try:
        root = ElementTree.parse(path).getroot()
    except ElementTree.ParseError:
        return None
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    return {
        key: sum(int(suite.get(key, "0")) for suite in suites)
        for key in ("tests", "failures", "errors", "skipped")
    }


def _coverage_percent(path: Path) -> float | None:
    if not path.exists():
        return None
    try:
        root = ElementTree.parse(path).getroot()
        return float(root.get("line-rate", "0")) * 100
    except (ElementTree.ParseError, ValueError):
        return None


def build_summary(junit: Path, coverage: Path) -> str:
    counts = _junit_counts(junit)
    lines = [MARKER, "## Koba Genesis CI", ""]
    if counts is None:
        lines.append("- **Tests:** report unavailable")
    else:
        lines.append(
            f"- **Tests:** {counts['tests']} tests, {counts['failures']} failures, "
            f"{counts['errors']} errors, {counts['skipped']} skipped"
        )
    percentage = _coverage_percent(coverage)
    if percentage is None:
        lines.append("- **Coverage:** report unavailable")
    else:
        lines.append(f"- **Coverage:** {percentage:.1f}% lines")

    server = os.environ.get("GITHUB_SERVER_URL", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if server and repository and run_id:
        lines.extend(["", f"[Workflow run]({server}/{repository}/actions/runs/{run_id})"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build_summary(args.junit, args.coverage), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
