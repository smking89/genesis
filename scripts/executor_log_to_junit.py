#!/usr/bin/env python3
"""Convert the Koba Genesis executor harness's PASS/FAIL log to JUnit XML."""

from __future__ import annotations

import sys
from pathlib import Path
from xml.etree import ElementTree


def parse_cases(text: str) -> list[tuple[str, bool]]:
    cases: list[tuple[str, bool]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("PASS "):
            cases.append((line[5:].strip(), True))
        elif line.startswith("FAIL "):
            cases.append((line[5:].strip(), False))
    return cases


def write_report(log_path: Path, output_path: Path) -> int:
    if log_path.exists():
        cases = parse_cases(log_path.read_text(encoding="utf-8", errors="replace"))
    else:
        cases = []
    found_results = bool(cases)
    if not cases:
        cases = [("executor harness produced no PASS/FAIL results", False)]

    failures = sum(1 for _, passed in cases if not passed)
    suite = ElementTree.Element(
        "testsuite",
        name="executor",
        tests=str(len(cases)),
        failures=str(failures),
        errors="0",
        skipped="0",
    )
    for description, passed in cases:
        case = ElementTree.SubElement(
            suite,
            "testcase",
            classname="KobaGenesisAgent.ExecutorTests",
            name=description,
        )
        if not passed:
            ElementTree.SubElement(case, "failure", message="executor check failed")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    ElementTree.ElementTree(suite).write(output_path, encoding="utf-8", xml_declaration=True)
    print(f"executor JUnit: {len(cases)} checks, {failures} failures")
    # The executor command owns the pass/fail exit status. This converter only
    # fails when it could not produce a useful report at all.
    return 0 if found_results else 1


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: executor_log_to_junit.py <executor.log> <executor.xml>", file=sys.stderr)
        return 2
    return write_report(Path(argv[1]), Path(argv[2]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
