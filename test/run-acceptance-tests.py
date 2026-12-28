#!/usr/bin/env python3
"""
Contract checks for skills/zul-writer/scripts/check-acceptance.py.

The script checks the structure of the acceptance spec (end of Step 1) and of the result file a
verifier writes (Step 6): table columns, unique ids, the 40-check limit, one line per check,
verdict words, a quoted value on every fail, layout-defect lines, the round number, and the
mechanical part of round 2's check list. Fixtures sit in test/acceptance/.

No browser, no network. Run with:
    uv run test/run-acceptance-tests.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from _harness import run_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "zul-writer" / "scripts" / "check-acceptance.py"
FIXTURES = Path(__file__).resolve().parent / "acceptance"

SPEC_HEAD = "# Acceptance: p.zul\n\n## Assumptions\n- A1: none\n\n## Checks\n"
TABLE_HEAD = "| ID | Start | Steps | Expect |\n|---|---|---|---|\n"


def spec_with(rows: int) -> str:
    return SPEC_HEAD + TABLE_HEAD + "".join(f"| C{i} | s | t | e |\n" for i in range(1, rows + 1))


def run(spec, result=None, spec_dir=None):
    """Run the script on spec/result given as fixture names or literal text; return (exit code, stdout)."""
    with tempfile.TemporaryDirectory() as tmp:
        def place(content, name):
            if "\n" not in content and (FIXTURES / content).is_file():
                return str(FIXTURES / content)
            path = Path(tmp) / (spec_dir or "") / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return str(path)

        args = [place(spec, "p.acceptance.md")] + ([place(result, "p.acceptance-result.md")] if result else [])
        done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout


def check_a_good_spec_passes():
    code, out = run("good.acceptance.md")
    assert code == 0 and "ACCEPTANCE_SPEC: ok (3 checks)" in out, out


def check_a_spec_without_assumptions_or_with_a_repeated_id_fails():
    code, out = run("bad.acceptance.md")
    assert code == 1 and "no Assumptions section" in out and "C1: id used twice" in out, out


def check_a_spec_needs_the_four_columns():
    code, out = run(SPEC_HEAD + "| ID | Steps | Expect |\n|---|---|---|\n| C1 | t | e |\n")
    assert code == 1 and "columns ID | Start | Steps | Expect" in out, out


def check_forty_checks_are_allowed_and_forty_one_are_not():
    assert run(spec_with(40))[0] == 0
    code, out = run(spec_with(41))
    assert code == 1 and "41 checks; at most 40" in out, out


def check_a_spec_under_src_fails():
    code, out = run(spec_with(1), spec_dir="src/main")
    assert code == 1 and "is under src/" in out, out


def check_a_good_result_reports_counts_and_the_round_two_list():
    code, out = run("good.acceptance.md", "good.acceptance-result.md")
    assert code == 0 and "ACCEPTANCE_RESULT: ok" in out, out
    for line in ("ROUND: 1", "CHECKS: 1 pass, 1 fail, 1 cannot check", "LAYOUT_DEFECTS: 1 open",
                 "ROUND2_FAILED: C2", "ROUND2_LAYOUT: L1 -> C2"):
        assert line in out, out


def check_a_bad_result_lists_each_problem():
    code, out = run("bad.acceptance.md", "bad.acceptance-result.md")
    assert code == 1, out
    for problem in ("C1 has more than one line", "C9 is not a check in the spec", "malformed line: C3 | maybe"):
        assert problem in out, out


def check_every_spec_check_needs_a_line():
    code, out = run(spec_with(2), "## Round 1\nC1 | pass | seen 1\n")
    assert code == 1 and "round 1: C2 has no line" in out, out


def check_a_fail_must_quote_a_seen_value():
    code, out = run(spec_with(1), "## Round 1\nC1 | fail | the total is wrong\n")
    assert code == 1 and "C1 fails without 'seen <value>'" in out, out


def check_a_result_without_a_round_section_fails():
    code, out = run(spec_with(1), "C1 | pass | seen 1\n")
    assert code == 1 and "no '## Round 1' section" in out, out


def check_round_two_replaces_round_one_verdicts_and_lists_nothing_more():
    result = ("## Round 1\nC1 | fail | seen 1 expected 2\nC2 | pass | seen 2\n"
              "## Round 2\nC1 | pass | seen 2\n")
    code, out = run(spec_with(2), result)
    assert code == 0 and "ROUND: 2" in out and "CHECKS: 2 pass, 0 fail, 0 cannot check" in out, out
    assert "ROUND2" not in out, out


CHECKS = [
    ("good spec passes            ", check_a_good_spec_passes),
    ("no assumptions / repeated id", check_a_spec_without_assumptions_or_with_a_repeated_id_fails),
    ("four columns required       ", check_a_spec_needs_the_four_columns),
    ("40 ok, 41 not               ", check_forty_checks_are_allowed_and_forty_one_are_not),
    ("spec under src/ fails       ", check_a_spec_under_src_fails),
    ("good result: counts, round 2", check_a_good_result_reports_counts_and_the_round_two_list),
    ("bad result lists problems   ", check_a_bad_result_lists_each_problem),
    ("every check needs a line    ", check_every_spec_check_needs_a_line),
    ("fail quotes a seen value    ", check_a_fail_must_quote_a_seen_value),
    ("round section required      ", check_a_result_without_a_round_section_fails),
    ("round 2 supersedes round 1  ", check_round_two_replaces_round_one_verdicts_and_lists_nothing_more),
]


if __name__ == "__main__":
    sys.exit(run_checks(CHECKS))
