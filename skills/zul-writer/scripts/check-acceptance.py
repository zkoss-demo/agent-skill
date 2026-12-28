#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Acceptance Spec and Result Checker

Checks the two files Step 1 and Step 6 pass between agents (references/acceptance-spec.md,
steps/6-verify.md), so their structure is a fact the script reports instead of a list the agent
re-reads:

    uv run check-acceptance.py <page>.acceptance.md                           # spec, end of Step 1
    uv run check-acceptance.py <page>.acceptance.md <page>.acceptance-result.md   # result, Step 6

Spec: a Checks table with ID | Start | Steps | Expect columns, unique C-ids, at most 40 checks,
an Assumptions section, and a location outside src/.

Result: one `## Round N` section per round. Round 1 has exactly one line per spec check,
`C2 | fail | seen ...`, verdict pass / fail / cannot check; a fail quotes what was seen. Layout
defects are `L1 | <finding> | seen in C5, C8`. Later rounds hold only the re-run checks.

Output is `KEY: value` lines; problems are listed under the line that counts them. Exit code: 0
when the structure is sound, 1 when it is not, 2 for a file that cannot be read. What the script
cannot decide stays with the agent: whether the spec's checks are the right ones, and which other
checks a fix touches (round 2's third list in 6-verify.md).
"""

import argparse
import re
import sys
from pathlib import Path

MAX_CHECKS = 40
SPEC_COLUMNS = ["id", "start", "steps", "expect"]
VERDICTS = ("pass", "fail", "cannot check")

CHECK_ID = re.compile(r'^C\d+$')
ASSUMPTIONS_HEADING = re.compile(r'^#{1,6}\s+assumptions\b', re.I | re.M)
ROUND_HEADING = re.compile(r'^#{1,6}\s+round\s+(\d+)\b', re.I)
RESULT_LINE = re.compile(r'^\s*[-*]?\s*(C\d+)\s*\|\s*(pass|fail|cannot check)\s*\|\s*(.*?)\s*$', re.I)
LAYOUT_LINE = re.compile(r'^\s*[-*]?\s*(L\d+)\s*\|\s*(.*?)\s*\|\s*seen in\s+(C\d+(?:\s*,\s*C\d+)*)\s*$', re.I)
SEEN_VALUE = re.compile(r'^seen\s+\S', re.I)


def table_rows(text: str) -> list:
    """Cells of every `|` table row, header and separator rows included."""
    return [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in text.splitlines() if line.strip().startswith("|")]


def check_spec(path: Path, text: str) -> tuple:
    """Return (check ids in order, problems)."""
    problems = []
    if "src" in path.resolve().parts:
        problems.append(f"{path} is under src/: the spec is not part of the app")
    if not ASSUMPTIONS_HEADING.search(text):
        problems.append("no Assumptions section")

    rows = table_rows(text)
    header = [cell.lower() for cell in rows[0]] if rows else []
    if header[:4] != SPEC_COLUMNS:
        problems.append("no Checks table with the columns ID | Start | Steps | Expect")
        return [], problems

    ids = []
    for row in rows[1:]:
        if set("".join(row)) <= set("-: "):
            continue
        if not CHECK_ID.match(row[0]) or len(row) != len(SPEC_COLUMNS):
            problems.append(f"malformed check row: {' | '.join(row)[:60]}")
        elif row[0] in ids:
            problems.append(f"{row[0]}: id used twice")
        else:
            ids.append(row[0])
    if not ids:
        problems.append("the Checks table has no checks")
    if len(ids) > MAX_CHECKS:
        problems.append(f"{len(ids)} checks; at most {MAX_CHECKS} (Step 6 renders once per check)")
    return ids, problems


def split_rounds(text: str) -> dict:
    """Map round number -> that section's lines."""
    rounds, current = {}, None
    for line in text.splitlines():
        heading = ROUND_HEADING.match(line)
        if heading:
            current = int(heading.group(1))
            rounds[current] = []
        elif current is not None:
            rounds[current].append(line)
    return rounds


def check_round(number: int, lines: list, spec_ids: list) -> tuple:
    """Return ({check id: (verdict, detail)}, {layout id: seen-in ids}, problems) for one round."""
    problems, verdicts, layout = [], {}, {}
    for line in lines:
        result = RESULT_LINE.match(line)
        defect = LAYOUT_LINE.match(line)
        if result:
            cid, verdict, detail = result.group(1), result.group(2).lower(), result.group(3)
            if cid not in spec_ids:
                problems.append(f"round {number}: {cid} is not a check in the spec")
            elif cid in verdicts:
                problems.append(f"round {number}: {cid} has more than one line")
            elif not detail:
                problems.append(f"round {number}: {cid} {verdict} quotes nothing")
            elif verdict == "fail" and not SEEN_VALUE.match(detail):
                problems.append(f"round {number}: {cid} fails without 'seen <value>'")
            else:
                verdicts[cid] = (verdict, detail)
        elif defect:
            layout[defect.group(1)] = re.findall(r'C\d+', defect.group(3))
        elif re.match(r'^\s*[-*]?\s*[CL]\d+\s*\|', line):
            problems.append(f"round {number}: malformed line: {line.strip()[:60]}")
    if number == 1:
        problems += [f"round 1: {cid} has no line" for cid in spec_ids if cid not in verdicts]
    return verdicts, layout, problems


def check_result(text: str, spec_ids: list) -> tuple:
    """Return (report lines, problems)."""
    rounds = split_rounds(text)
    if 1 not in rounds:
        return [], ["no '## Round 1' section"]
    problems, final, layout = [], {}, {}
    for number in sorted(rounds):
        verdicts, defects, found = check_round(number, rounds[number], spec_ids)
        problems += found
        final.update(verdicts)
        layout.update(defects)
    latest = max(rounds)
    tally = [sum(1 for verdict, _ in final.values() if verdict == name) for name in VERDICTS]
    report = [f"ROUND: {latest}",
              f"CHECKS: {tally[0]} pass, {tally[1]} fail, {tally[2]} cannot check",
              f"LAYOUT_DEFECTS: {len(layout)} open"]
    if latest == 1:
        report += round_two_lists(rounds[1], spec_ids, layout)
    return report, problems


def round_two_lists(lines: list, spec_ids: list, layout: dict) -> list:
    """The mechanical part of round 2's check list: failed ids, and one render per layout defect."""
    verdicts = check_round(1, lines, spec_ids)[0]
    failed = [cid for cid in spec_ids if verdicts.get(cid, ("",))[0] == "fail"]
    report = []
    if failed:
        report.append(f"ROUND2_FAILED: {', '.join(failed)}")
    if layout:
        report.append("ROUND2_LAYOUT: " + ", ".join(f"{lid} -> {seen[0]}" for lid, seen in layout.items() if seen))
    if report:
        report.append("NEXT: round 2 also re-runs every check whose Steps or Expect names a control or "
                      "value that a failed check names; add those yourself.")
    return report


def read(path: str):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as failure:
        print(f"ERROR: {failure}", file=sys.stderr)
        return None


def print_problems(label: str, problems: list) -> None:
    print(f"{label}: {len(problems)} problem{'s' if len(problems) != 1 else ''}")
    for problem in problems:
        print(f"  - {problem}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check an acceptance spec and, optionally, its result file.")
    parser.add_argument("spec", help="<page>.acceptance.md")
    parser.add_argument("result", nargs="?", help="<page>.acceptance-result.md")
    args = parser.parse_args(argv)

    spec_text = read(args.spec)
    result_text = read(args.result) if args.result else ""
    if spec_text is None or result_text is None:
        return 2

    ids, problems = check_spec(Path(args.spec), spec_text)
    if problems:
        print_problems("ACCEPTANCE_SPEC", problems)
    else:
        print(f"ACCEPTANCE_SPEC: ok ({len(ids)} checks)")
    failed = bool(problems)

    if args.result:
        report, problems = check_result(result_text, ids)
        if problems:
            print_problems("ACCEPTANCE_RESULT", problems)
        else:
            print("ACCEPTANCE_RESULT: ok")
        print("\n".join(report))
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
