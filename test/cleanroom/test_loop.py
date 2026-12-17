"""Unit tests for loop.py's stop rules, case selection and ledger.

    uv run --with pytest pytest test/cleanroom/test_loop.py
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import loop  # noqa: E402


def entry(case="T01", started="2026-01-01T00:00:00", errors=0, passes=5, score=20, run=None):
    """A synthetic ledger entry; F and V passes are lumped into the F side."""
    return {
        "case": case, "run": run or f"{case}-{started}", "started": started, "residual_errors": errors,
        "functional": {"pass": passes, "total": 10, "untestable": 0},
        "visual": {"pass": 0, "total": 0, "untestable": 0},
        "impeccable": None if score is None else {"score": score, "max": 40},
    }


def runs(*points, case="T01"):
    """Entries from (errors, passes, score) tuples, one per day."""
    return [entry(case, f"2026-01-{i + 1:02d}", *p) for i, p in enumerate(points)]


# ---- functional improvement

@pytest.mark.parametrize("previous, current, expected", [
    ((3, 5), (2, 5), True),    # fewer errors
    ((3, 5), (2, 1), True),    # fewer errors beat fewer passes
    ((2, 5), (2, 6), True),    # same errors, more passes
    ((2, 5), (2, 5), False),   # no change
    ((2, 5), (3, 9), False),   # more errors, whatever the passes
    ((2, 5), (2, 4), False),   # same errors, fewer passes
])
def test_functional_improved(previous, current, expected):
    assert loop.functional_improved(previous, current) is expected


def test_delivery_failure_is_worse_than_any_error_count():
    failed = entry(errors=None, passes=0)
    assert loop.functional_value(failed) == (loop.UNKNOWN, 0)
    assert loop.functional_improved(loop.functional_value(failed), loop.functional_value(entry(errors=9, passes=0)))


# ---- aesthetic improvement

@pytest.mark.parametrize("previous, current, expected", [(20, 22, True), (20, 21, False), (20, 20, False), (20, 30, True), (20, 10, False)])
def test_aesthetic_improved_needs_the_minimum_gain(previous, current, expected):
    assert loop.aesthetic_improved(previous, current) is expected


def test_missing_impeccable_score_counts_as_zero():
    assert loop.aesthetic_value(entry(score=None)) == 0


# ---- stopping

def test_first_run_is_a_baseline_and_nothing_stops():
    state = loop.analyze_case(runs((3, 5, 20)))
    assert state["functional"]["streak"] == 0 and state["stop_reason"] is None


def test_improvement_resets_the_streak():
    state = loop.analyze_case(runs((3, 5, 20), (3, 5, 20), (1, 6, 25)))
    assert state["functional"]["streak"] == 0 and not state["functional"]["stopped"]


def test_dimension_stops_after_two_consecutive_non_improvements():
    state = loop.analyze_case(runs((3, 5, 20), (3, 5, 30), (3, 5, 31), (3, 5, 31)))
    assert state["functional"]["stopped"]
    assert state["aesthetic"]["stopped"]  # 20 -> 30 improved, then +1, +0
    assert state["stop_reason"] == "both"


def test_one_dimension_stopped_keeps_the_case_open():
    state = loop.analyze_case(runs((3, 5, 20), (3, 5, 25), (3, 5, 30)))
    assert state["functional"]["stopped"] and not state["aesthetic"]["stopped"]
    assert state["stop_reason"] is None


def test_stopped_dimension_is_flagged_when_it_regresses():
    state = loop.analyze_case(runs((3, 5, 30), (3, 5, 30), (3, 5, 30), (3, 5, 24)))
    assert state["aesthetic"]["stopped"] and state["aesthetic"]["regressed"]
    assert not state["functional"]["regressed"]


def test_stopped_dimension_does_not_restart_on_a_later_improvement():
    state = loop.analyze_case(runs((3, 5, 20), (3, 5, 20), (3, 5, 20), (0, 9, 20)))
    assert state["functional"]["stopped"] and not state["functional"]["regressed"]


def test_functional_regression_is_more_errors_or_fewer_passes_at_equal_errors():
    base = [(3, 5, 20), (3, 5, 20), (3, 5, 20)]
    assert loop.analyze_case(runs(*base, (4, 5, 20)))["functional"]["regressed"]
    assert loop.analyze_case(runs(*base, (3, 4, 20)))["functional"]["regressed"]
    assert not loop.analyze_case(runs(*base, (3, 5, 20)))["functional"]["regressed"]


def test_case_stops_at_the_run_cap_even_when_dimensions_keep_improving():
    improving = [(10 - i, i, 10 + 3 * i) for i in range(loop.RUN_CAP)]
    assert loop.analyze_case(runs(*improving[:-1]))["stop_reason"] is None
    assert loop.analyze_case(runs(*improving))["stop_reason"] == "cap"


# ---- next

def test_next_picks_one_text_and_one_image_least_recently_run_first():
    by_case = {"T01": runs((0, 5, 20), case="T01"), "T02": [], "I01": runs((0, 5, 20), case="I01")}
    by_case["T01"][0]["started"] = "2026-02-01"
    assert loop.suggest_next(["T01", "T02", "I01"], by_case, set()) == ["T02", "I01"]


def test_next_prefers_never_run_over_old_runs():
    old = runs((0, 5, 20), case="T01")
    assert loop.suggest_next(["T01", "T02"], {"T01": old}, set()) == ["T02", "T01"]


def test_next_skips_hold_outs_and_stopped_cases():
    stopped = runs((3, 5, 20), (3, 5, 20), (3, 5, 20), case="T01")
    stopped = [{**e, "impeccable": {"score": 20, "max": 40}} for e in stopped]
    picked = loop.suggest_next(["T01", "T02", "T03", "I01"], {"T01": stopped}, {"T03"})
    assert picked == ["T02", "I01"]


def test_next_fills_with_the_other_kind_when_one_kind_is_missing():
    assert loop.suggest_next(["T01", "T02", "T03"], {}, set()) == ["T01", "T02"]


def test_next_returns_nothing_when_everything_is_closed():
    assert loop.suggest_next(["T01"], {}, {"T01"}) == []


# ---- catalog

def test_hold_out_ids_read_from_the_catalog(tmp_path):
    (tmp_path / "CATALOG.md").write_text(
        "| ID | 類型 | 組 |\n|---|---|---|\n| T01 | 文字 | 練習 |\n| T08 | 文字 | **保留** |\n", encoding="utf-8")
    assert loop.hold_out_ids(str(tmp_path)) == {"T08"}


def test_case_ids_use_the_prefix_of_the_directory_name(tmp_path):
    (tmp_path / "T01-business-partner").mkdir()
    (tmp_path / "I03-shipment").mkdir()
    (tmp_path / "CATALOG.md").write_text("x")
    assert loop.case_ids(str(tmp_path)) == ["I03", "T01"]


# ---- ledger

def test_ledger_round_trip_append_and_replace(tmp_path):
    ledger = loop.Ledger(str(tmp_path / "sub" / "ledger.json"))
    assert ledger.entries() == []
    first, second = entry(run="r1"), entry(run="r2", errors=1)
    ledger.append(first)
    ledger.append(second)
    assert ledger.entries() == [first, second]
    redone = {**first, "residual_errors": 7, "rejudged": "now"}
    ledger.replace("r1", redone)
    assert ledger.entries() == [redone, second]


def test_ledger_replace_of_unknown_run_fails(tmp_path):
    ledger = loop.Ledger(str(tmp_path / "ledger.json"))
    ledger.append(entry(run="r1"))
    with pytest.raises(KeyError):
        ledger.replace("nope", entry(run="nope"))
    assert [e["run"] for e in ledger.entries()] == ["r1"]


def test_status_row_for_a_never_run_hold_out_case():
    row = loop.status_row("T08", [], {"T08"})
    assert row[:3] == ["T08", "hold-out", "0"] and row[-1] == "open"


def test_pick_page_prefers_the_reported_page():
    urls = ["http://localhost:1/erp-ui/fragment.zul", "http://localhost:1/erp-ui/index.zul",
            "http://localhost:1/erp-ui/pages/main.zul"]
    assert loop.pick_page(urls, ["pages/main.zul"]) == urls[2]
    assert loop.pick_page(urls, ["missing.zul"]) == urls[1]
    assert loop.pick_page(urls[:1]) == urls[0]


def test_impeccable_summary_scales_not_applicable_judgments_to_40():
    sev = {"P0": 0, "P1": 0, "P2": 1, "P3": 2}
    got = loop.impeccable_summary([{"score": 39, "max": 40, "by_severity": sev},
                                   {"score": 26, "max": 28, "by_severity": sev}])
    assert got["score"] == 38.1 and got["max"] == 40 and got["scores"] == ["39/40", "26/28"]
