#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
ZUL Writer Step 1 Question Planner

Decides which of Step 1's questions still need asking. A question is answered, and not asked,
when the project already says it (inspect-project.py's facts) or when the agent read it out of
the request and passed it as a flag. Only the rest is printed, shaped for a question tool:
each question has 2-4 options and a header of at most 12 characters, so it can be handed to
Claude Code's AskUserQuestion as it stands. The script never prompts: an agent runs it with no
terminal on stdin, so asking is the agent's job.

With --unattended nothing is asked: each open question takes its default (QUESTIONS, with the
reason in WHY_DEFAULT) and is listed under defaults_used, except purpose and layout, which
have no default and are listed under unresolved for the agent to settle from the request.

Output is one JSON object on stdout:

    {"answered":      {"<id>": {"value": ..., "source": ...}},
     "ask":           [{"id", "header", "question", "options": [{"label", "description"}], "default"}],
     "batches":       [["<id>", ...]],
     "instructions":  ["..."],
     "unresolved":    [{"id", "instruction"}],
     "defaults_used": [{"id", "value", "why"}],
     "notes":         ["..."]}

No usage ping: like inspect-project.py, this runs inside a skill invocation that already
reports itself through validate-zul.py.

Usage:
    uv run clarify.py [<project-dir> | <page.zul>] [--purpose P] [--pattern mvc|mvvm]
                      [--data static|model] [--layout L] [--zk-version 9|10|11]
                      [--charts] [--dense] [--unattended]
"""

import argparse
import contextlib
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

MAX_QUESTIONS_PER_CALL = 4  # AskUserQuestion's limit

SCRIPTS_DIR = Path(__file__).resolve().parent
FACT_LINE = re.compile(r'^([A-Z_]+): (.*)$')

PURPOSES = ["form", "list", "dashboard", "dialog", "master-detail", "search", "other"]
LAYOUTS = ["borderlayout", "vlayout", "hlayout", "grid", "tabbox", "combined"]

QUESTIONS = {
    "zk_version": {
        "header": "ZK version",
        "question": "Which ZK version does this project use?",
        "options": [
            ("11.x", "ZK 11 with the Marble theme and its z-* utility classes."),
            ("10.x", "ZK 10; the validators fall back to this version."),
            ("9 or before", "ZK 9.x or older."),
        ],
        "default": "10",
    },
    "purpose": {
        "header": "Purpose",
        "question": "What is the page for (other: dialog/popup, search and results, ...)?",
        "options": [
            ("Data entry form", "Fields the user fills in and submits."),
            ("Data list / grid", "Rows of records to browse, sort or select."),
            ("Dashboard", "Several summary panels, figures or charts on one screen."),
            ("Master-detail", "A list whose selected row opens its details beside or below."),
        ],
    },
    "pattern": {
        "header": "Pattern",
        "question": "Should the page use MVC or MVVM?",
        "options": [
            ("MVVM", "A ViewModel with @bind/@command data binding; testable, needs more ZK familiarity."),
            ("MVC", "A Composer applied with apply= and wired components; straightforward, beginner-friendly."),
        ],
        "default": "mvc",
    },
    "data": {
        "header": "Data",
        "question": "Is the page's content fixed in the markup, or supplied by the controller?",
        "options": [
            ("Static", "Rows and text written in the ZUL; right for a layout, mockup or demo."),
            ("Model-driven", "The controller supplies a model; right for anything backed by real data."),
        ],
        "default": "static",
    },
    "layout": {
        "header": "Layout",
        "question": "Which layout should the page use (other: hlayout, combined, ...)?",
        "options": [
            ("Borderlayout", "North/west/center/east/south regions; an application shell."),
            ("Vlayout", "Sections stacked top to bottom."),
            ("Grid-based", "Label/field pairs aligned in rows and columns."),
            ("Tabbox", "Content split across tabs."),
        ],
    },
    "charts": {
        "header": "ZK Charts",
        "question": "The project has no ZK Charts dependency. Add org.zkoss.chart:zkcharts?",
        "options": [
            ("Add ZK Charts", "Add the dependency; read references/charts-guidelines.md first."),
            ("No charts", "Show the figures without a chart component."),
        ],
        "default": "do not add",
    },
    "density": {
        "header": "Density",
        "question": "This page is data-dense. Switch the project to compact density?",
        "options": [
            ("Keep current", "Leave the theme alone; a switch repaints every page in the app."),
            ("Compact", "Marble's compact density on ZK 11+, the iceblue_c theme on ZK 10 and earlier."),
        ],
        "default": "keep",
    },
}

WHY_DEFAULT = {
    "zk_version": "no build file names a version; validate-zul.py falls back to 10 too",
    "pattern": "the project is not unanimous; MVC is the smaller thing to get right unattended",
    "data": "a page starts as literal rows anyway; model-driven only when the request names a data source",
    "charts": "adding a dependency is not something to do while nobody is looking",
    "density": "switching density repaints every page in the app",
}

UNRESOLVED = {
    "purpose": "no default: read the page's purpose out of the request",
    "layout": "no default: derive the layout from the purpose and say how you derived it",
}


def batches_of(question_ids: list) -> list:
    return [question_ids[i:i + MAX_QUESTIONS_PER_CALL]
            for i in range(0, len(question_ids), MAX_QUESTIONS_PER_CALL)]


def instructions_for(result: dict, unattended: bool) -> list:
    rules = []
    if result["ask"]:
        rules.append("Ask the questions in `ask` with your question tool, one call per list in "
                     "`batches` (at most 4 questions each).")
        rules.append("Hand the options over as they stand: do not reword them and do not add "
                     "\"(Recommended)\" -- the choices are offered with equal weight on purpose.")
    if unattended:
        rules.append("Nobody is asked. Name every entry of `defaults_used` in the final report.")
    return rules


def project_facts(target: str) -> dict:
    """Run inspect-project.py in-process and keep its top-level `KEY: value` lines."""
    spec = importlib.util.spec_from_file_location("inspect_project", SCRIPTS_DIR / "inspect-project.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        module.main([target])
    facts = {}
    for line in buffer.getvalue().splitlines():
        match = FACT_LINE.match(line)
        if match:
            facts.setdefault(match.group(1), match.group(2))
    return facts


def first_word(value: str) -> str:
    return value.split(" ", 1)[0]


def source_of(value: str) -> str:
    match = re.search(r'\(from ([^)\s]+)', value)
    return match.group(1) if match else "project"


def plan(facts: dict, args) -> dict:
    answered, open_ids, notes = {}, [], []

    version = facts.get("ZK_VERSION", "")
    if version and "(default" not in version:
        answered["zk_version"] = {"value": first_word(version), "source": source_of(version)}
    elif args.zk_version:
        answered["zk_version"] = {"value": args.zk_version, "source": "request"}
    else:
        open_ids.append("zk_version")
    major = answered.get("zk_version", {}).get("value", "").split(".")[0]
    if major.isdigit() and int(major) >= 11:
        notes.append("ZK 11+: fetch the utility-class list now -- see 'Fetching the list' in "
                     "references/marble-utility-classes.md")

    if args.purpose:
        answered["purpose"] = {"value": args.purpose, "source": "request"}
    else:
        open_ids.append("purpose")

    page_pattern = facts.get("PAGE_PATTERN")
    project_pattern = first_word(facts.get("PATTERN", "none"))
    if args.pattern:
        answered["pattern"] = {"value": args.pattern, "source": "request"}
    elif page_pattern in ("mvc", "mvvm"):
        answered["pattern"] = {"value": page_pattern, "source": "page"}
    elif project_pattern in ("mvc", "mvvm"):
        counts = facts["PATTERN"].split(" ", 1)[1]
        answered["pattern"] = {"value": project_pattern,
                               "source": f"project: every page with a controller is {project_pattern} {counts}"}
    else:
        open_ids.append("pattern")
        if project_pattern == "mixed":
            notes.append(f"The project mixes patterns {facts['PATTERN'].split(' ', 1)[1]}; "
                         "write one pattern per page.")

    for qid, flag in (("data", args.data), ("layout", args.layout)):
        if flag:
            answered[qid] = {"value": flag, "source": "request"}
        else:
            open_ids.append(qid)

    if args.charts:
        charts = facts.get("ZKCHARTS", "none")
        if charts.startswith("none"):
            open_ids.append("charts")
        else:
            answered["charts"] = {"value": charts, "source": source_of(charts)}
        notes.append("Charts: read references/charts-guidelines.md before writing chart code.")

    theme = facts.get("THEME", "default")
    density = facts.get("DENSITY", "not set")
    edition = facts.get("ZK_EDITION", "")
    if edition:
        answered["edition"] = {"value": first_word(edition),
                               "source": "default" if edition.startswith("unknown") else "build file"}

    answered["theme"] = {"value": f"{first_word(theme)}, density {first_word(density) if density != 'not set' else 'not set'}",
                         "source": "zk.xml" if "(from" in theme + density else "default"}
    already_compact = density.startswith("compact") or first_word(theme).endswith("_c")
    if args.dense and not already_compact:
        open_ids.append("density")

    result = {"answered": answered, "ask": [], "batches": [], "instructions": [],
              "unresolved": [], "defaults_used": [], "notes": notes}
    for qid in open_ids:
        spec = QUESTIONS[qid]
        if not args.unattended:
            question = {"id": qid, "header": spec["header"], "question": spec["question"],
                        "options": [{"label": label, "description": text} for label, text in spec["options"]]}
            if "default" in spec:
                question["default"] = spec["default"]
            result["ask"].append(question)
        elif qid in UNRESOLVED:
            result["unresolved"].append({"id": qid, "instruction": UNRESOLVED[qid]})
        else:
            result["defaults_used"].append({"id": qid, "value": spec["default"], "why": WHY_DEFAULT[qid]})
    if args.unattended and "density" in open_ids:
        notes.append("Compact density exists: Marble's compact for ZK 11+, iceblue_c for ZK 10 and earlier.")
    result["batches"] = batches_of([question["id"] for question in result["ask"]])
    result["instructions"] = instructions_for(result, args.unattended)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Print which of Step 1's questions are already answered and which to ask.")
    parser.add_argument("target", nargs="?", default=".",
                        help="project directory or a .zul inside it (default: current directory)")
    parser.add_argument("--purpose", choices=PURPOSES, help="page purpose, as the request states it")
    parser.add_argument("--pattern", choices=["mvc", "mvvm"], help="pattern, if the request names one")
    parser.add_argument("--data", choices=["static", "model"], help="static rows or a controller model")
    parser.add_argument("--layout", choices=LAYOUTS, help="layout, as the request or mockup shows it")
    parser.add_argument("--zk-version", choices=["9", "10", "11"],
                        help="used only when the build file names no ZK version")
    parser.add_argument("--charts", action="store_true", help="the page needs a chart")
    parser.add_argument("--dense", action="store_true", help="the page is data-dense")
    parser.add_argument("--unattended", action="store_true",
                        help="nobody to ask: apply the defaults instead of printing questions")
    args = parser.parse_args(argv)

    if not Path(args.target).exists():
        print(f"ERROR: not found: {args.target}", file=sys.stderr)
        return 2
    print(json.dumps(plan(project_facts(args.target), args), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
