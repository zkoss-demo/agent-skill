#!/usr/bin/env python3
"""Runner for the zul-writer improvement loop (tasks/zul-writer-improvement-loop.md).

    python3 test/cleanroom/loop.py run <case-id> --skill-ref <ref> --skill-version <x.y.z> [--jar <jar>] [--run <name>]
    python3 test/cleanroom/loop.py pair <id1> <id2> ...same options
    python3 test/cleanroom/loop.py rejudge <run>
    python3 test/cleanroom/loop.py status
    python3 test/cleanroom/loop.py next

One run = writer sandbox -> Sonnet writer -> jetty on a free port -> the case's func.py ->
two judges (criteria, impeccable) -> result.json beside the sandbox + one ledger entry.
A delivery that cannot be served is a recorded delivery failure, not a crash of the tool.

Stop rules (D25, D29, D30): each run is compared only with the previous run of the same case,
functional and aesthetic separately; a dimension stops after STOP_AFTER consecutive
non-improvements; a case stops when both dimensions stopped or after RUN_CAP runs.
"""
import argparse
import concurrent.futures
import fcntl
import glob
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLEANROOM = os.path.join(REPO, "test", "cleanroom")
LOOP_DIR = os.path.join(REPO, "tasks", "eval-private", "loop")
DEFAULT_CASES_DIR = os.path.join(LOOP_DIR, "cases")
DEFAULT_LEDGER = os.path.join(LOOP_DIR, "ledger.json")
SANDBOX_PARENT = os.path.join(os.environ.get("CLEANROOM_ROOT", "/Users/Shared/zul-writer-cleanroom"), "loop")

AESTHETIC_MIN_GAIN = 2  # D30: a smaller change in the /40 score is judging noise
# Calibrated on the baseline round (2026-12-17): three single judgments of one screenshot set spread
# by up to 3 points (T10: 25, 28, 25), wider than AESTHETIC_MIN_GAIN, so a run's aesthetic score is
# the mean of this many independent impeccable judgments.
IMPECCABLE_JUDGES = 2
STOP_AFTER = 2  # D29: consecutive non-improvements that stop a dimension
RUN_CAP = 6  # D30
NEXT_COUNT = 2
HOLD_OUT_MARK = "**保留**"
SERVER_WAIT_SECONDS = 240
FUNC_TIMEOUT_SECONDS = 900
UNKNOWN = float("inf")  # an error count that could not be measured is worse than any count


# ---------------------------------------------------------------- ledger

class Ledger:
    """A JSON file {"entries": [...]}; every update locks, re-reads and rewrites it."""

    def __init__(self, path):
        self.path = path

    def entries(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)["entries"]

    def append(self, entry):
        self._update(lambda entries: entries.append(entry))

    def replace(self, run, entry):
        def swap(entries):
            for i, old in enumerate(entries):
                if old["run"] == run:
                    entries[i] = entry
                    return
            raise KeyError(f"no ledger entry for run {run}")
        self._update(swap)

    def _update(self, change):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            entries = self.entries()
            change(entries)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"entries": entries}, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)


# ---------------------------------------------------------------- stop rules

def functional_value(entry):
    """(residual errors, F+V passes); errors None (delivery failure) sorts as the worst."""
    errors = entry["residual_errors"]
    passes = entry["functional"]["pass"] + entry["visual"]["pass"]
    return (UNKNOWN if errors is None else errors, passes)


def aesthetic_value(entry):
    return (entry.get("impeccable") or {}).get("score") or 0


def functional_improved(previous, current):
    (prev_errors, prev_passes), (errors, passes) = previous, current
    return errors < prev_errors or (errors == prev_errors and passes > prev_passes)


def functional_worse(reference, current):
    return functional_improved(current, reference)


def aesthetic_improved(previous, current):
    return current - previous >= AESTHETIC_MIN_GAIN


def aesthetic_worse(reference, current):
    return current < reference


def track_dimension(values, improved, worse):
    """Walk a case's values oldest first.

    Returns the consecutive non-improvements, the value at which the dimension stopped
    (None while running) and whether the latest value is worse than that stop value.
    """
    streak, stop_value, regressed = 0, None, False
    for previous, current in zip(values, values[1:]):
        if stop_value is None:
            streak = 0 if improved(previous, current) else streak + 1
            if streak >= STOP_AFTER:
                stop_value = current
        else:
            regressed = worse(stop_value, current)
    return {"streak": streak, "stopped": stop_value is not None, "stop_value": stop_value, "regressed": regressed}


def analyze_case(entries):
    """Stop state of one case from its ledger entries, oldest first."""
    functional = track_dimension([functional_value(e) for e in entries], functional_improved, functional_worse)
    aesthetic = track_dimension([aesthetic_value(e) for e in entries], aesthetic_improved, aesthetic_worse)
    if functional["stopped"] and aesthetic["stopped"]:
        stop_reason = "both"
    elif len(entries) >= RUN_CAP:
        stop_reason = "cap"
    else:
        stop_reason = None
    return {"runs": len(entries), "functional": functional, "aesthetic": aesthetic, "stop_reason": stop_reason}


# ---------------------------------------------------------------- case catalog

def case_short_id(case_dir_name):
    return case_dir_name.split("-")[0]


def case_ids(cases_dir):
    return sorted(case_short_id(os.path.basename(d)) for d in glob.glob(os.path.join(cases_dir, "*")) if os.path.isdir(d))


def hold_out_ids(cases_dir):
    catalog = os.path.join(cases_dir, "CATALOG.md")
    if not os.path.exists(catalog):
        return set()
    with open(catalog, encoding="utf-8") as f:
        rows = [line.split("|") for line in f if line.startswith("|") and HOLD_OUT_MARK in line]
    return {cells[1].strip() for cells in rows}


def find_case_dir(cases_dir, case):
    for pattern in (case, case + "-*"):
        hits = sorted(d for d in glob.glob(os.path.join(cases_dir, pattern)) if os.path.isdir(d))
        if hits:
            return hits[0]
    raise SystemExit(f"no case directory for {case} under {cases_dir}")


def suggest_next(case_list, entries_by_case, hold_outs):
    """Two open practice cases, one text (T) and one image (I) when possible, least recently run first."""
    def last_started(case):
        runs = entries_by_case.get(case, [])
        return runs[-1]["started"] if runs else ""  # "" sorts first: never run

    open_cases = sorted((c for c in case_list if c not in hold_outs
                         and analyze_case(entries_by_case.get(c, []))["stop_reason"] is None),
                        key=lambda c: (last_started(c), c))
    picked = []
    for kind in ("T", "I"):
        first = next((c for c in open_cases if c.startswith(kind)), None)
        if first:
            picked.append(first)
    picked += [c for c in open_cases if c not in picked][:NEXT_COUNT - len(picked)]
    return picked[:NEXT_COUNT]


# ---------------------------------------------------------------- one run

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sh(cmd, env=None, timeout=None, **kw):
    return subprocess.run(cmd, env=env, timeout=timeout, capture_output=True, text=True, **kw)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def free_port():
    with socket.socket() as s:
        s.bind(("localhost", 0))
        return s.getsockname()[1]


def count_rows(criteria_md, letter):
    with open(criteria_md, encoding="utf-8") as f:
        return sum(1 for line in f if re.match(rf"\| {letter}\d+ ", line))


def tally(verdicts, total):
    return {"pass": verdicts.count("pass"), "total": total, "untestable": verdicts.count("untestable")}


def stop_process_group(proc):
    if proc.poll() is not None:
        return
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


def answers(url):
    try:
        urllib.request.urlopen(url, timeout=5).close()
    except urllib.error.HTTPError:
        pass  # an error page is still an answer; func.py records what it shows
    except (urllib.error.URLError, OSError):
        return False
    return True


def reported_pages(sandbox):
    """Page paths (under src/main/webapp) named in the writer's final report, which BRIEF.md asks for."""
    text = ""
    try:
        with open(sandbox + ".out/transcript.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("type") == "result":
                    text = event.get("result") or ""
    except OSError:
        pass
    return re.findall(r"src/main/webapp/([\w./-]+\.zul)", text)


def pick_page(urls, reported=()):
    """The page the writer reported, else index.zul, else the first page; a delivery may hold included fragments."""
    for path in reported:
        match = next((u for u in urls if u.endswith("/" + path)), None)
        if match:
            return match
    return next((u for u in urls if u.endswith("/index.zul")), urls[0])


def serve_delivery(sandbox, port, log_path):
    """Start jetty on the judging copy. Returns (process, page url, error); the caller must stop the process."""
    judge_dir = sandbox + ".judge"
    with open(log_path, "w") as log:
        proc = subprocess.Popen([os.path.join(CLEANROOM, "judge-env.sh"), sandbox, str(port)],
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    deadline = time.time() + SERVER_WAIT_SECONDS
    while not os.path.exists(os.path.join(judge_dir, "server.log")):  # created once the page list is printed
        if proc.poll() is not None or time.time() > deadline:
            return proc, None, "judge-env did not start: " + tail(log_path)
        time.sleep(0.5)
    with open(log_path, encoding="utf-8") as f:
        urls = re.findall(r"^\s+(http://localhost:\d+/\S+\.zul)\s*$", f.read(), re.M)
    if not urls:
        return proc, None, "no .zul page found in the delivery"
    url = pick_page(urls, reported_pages(sandbox))
    while not answers(url):
        if proc.poll() is not None:
            return proc, url, "jetty exited: " + tail(os.path.join(judge_dir, "server.log"))
        if time.time() > deadline:
            return proc, url, "page did not answer in time: " + tail(os.path.join(judge_dir, "server.log"))
        time.sleep(2)
    return proc, url, None


def tail(path, lines=5):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return " | ".join(f.read().strip().splitlines()[-lines:])
    except OSError:
        return "(no log)"


def run_func(func_py, url, out_dir, log_path):
    env = {**os.environ, "PYTHONPATH": CLEANROOM}  # func.py scripts import ab_judge_lib from here
    cmd = ["uv", "run", "--with", "playwright==1.59.0", "python", func_py, url, out_dir]
    try:
        result = sh(cmd, env=env, timeout=FUNC_TIMEOUT_SECONDS)
        output = result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        output = "func.py timed out"
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(output)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def judge(mode, brief, shots, out_json, criteria_md, mockup):
    """Run judge-score.sh; returns the parsed JSON, or {"error": ...} when the judge failed."""
    env = {**os.environ, "MOCKUP": mockup or ""}
    cmd = [os.path.join(CLEANROOM, "judge-score.sh"), mode, brief, shots, out_json] + ([criteria_md] if mode == "criteria" else [])
    result = sh(cmd, env=env)
    data = read_json(out_json)
    if result.returncode != 0 or data is None:
        return {"error": (result.stderr or result.stdout).strip()[-300:]}
    return data


def functional_summary(func_dir, criteria_md):
    functional = read_json(os.path.join(func_dir, "functional.json"))
    if functional is None:
        return tally([], count_rows(criteria_md, "F")), "func.py wrote no functional.json"
    return tally([r["verdict"] for r in functional.values()], len(functional)), None


def residual_errors(func_dir):
    errors = read_json(os.path.join(func_dir, "delivery-errors.json"))
    if errors is None:
        return None
    # func-S1.py and func-S4.py predate the loop cases and do not record server_errors.
    return len(errors["console_errors"]) + max(len(errors.get("server_errors", [])), errors["zk_error_boxes_max"])


def evaluate_delivery(sandbox, case_dir, brief, criteria_md, mockup):
    """Serve the delivery, run func.py, then both judges. Returns the evaluation part of a ledger entry."""
    func_dir, port = sandbox + ".func", free_port()
    evaluation = {"delivery_failure": None, "func_note": None, "judge_errors": [], "page": None}
    proc, url, failure = serve_delivery(sandbox, port, sandbox + ".judge-env.txt")
    try:
        evaluation["page"] = url
        if failure is None:
            run_func(os.path.join(case_dir, "func.py"), url, func_dir, sandbox + ".func.txt")
    finally:
        stop_process_group(proc)
    evaluation["delivery_failure"] = failure
    evaluation["residual_errors"] = None if failure else residual_errors(func_dir)
    evaluation["functional"], evaluation["func_note"] = functional_summary(func_dir, criteria_md)
    evaluation["visual"] = tally([], count_rows(criteria_md, "V"))
    evaluation["impeccable"] = None
    evaluation["judge_cost_usd"] = 0.0
    if failure or not glob.glob(os.path.join(func_dir, "*.png")):
        return evaluation
    criteria_out, impeccable_out = sandbox + ".score-criteria.json", sandbox + ".score-impeccable.json"
    impeccable_outs = [impeccable_out] + [impeccable_out.replace(".json", f"-{n}.json")
                                          for n in range(2, IMPECCABLE_JUDGES + 1)]
    with concurrent.futures.ThreadPoolExecutor(1 + IMPECCABLE_JUDGES) as pool:
        by_criteria = pool.submit(judge, "criteria", brief, func_dir, criteria_out, criteria_md, mockup)
        by_impeccable = [pool.submit(judge, "impeccable", brief, func_dir, out, None, mockup) for out in impeccable_outs]
        criteria, impeccables = by_criteria.result(), [f.result() for f in by_impeccable]
    for name, data in [("criteria", criteria)] + [("impeccable", d) for d in impeccables]:
        if "error" in data:
            evaluation["judge_errors"].append(f"{name}: {data['error']}")
    if "items" in criteria:
        evaluation["visual"] = tally([i["verdict"] for i in criteria["items"]], evaluation["visual"]["total"])
    scored = [d for d in impeccables if "score" in d]
    if scored:
        first = scored[0]
        evaluation["impeccable"] = impeccable_summary(scored)
    evaluation["judge_cost_usd"] = sum(d.get("_judge_cost_usd") or 0 for d in [criteria] + impeccables)
    return evaluation


def impeccable_summary(scored):
    """Mean of the judgments on the /40 scale. A judge may mark a heuristic not applicable, which
    lowers its max (e.g. 26/28); averaging raw totals would read that as a much worse page."""
    on_40 = [d["score"] * 40 / d["max"] for d in scored]
    return {"score": round(sum(on_40) / len(on_40), 1), "max": 40,
            "scores": [f"{d['score']}/{d['max']}" for d in scored], **scored[0]["by_severity"]}


def case_files(case_dir):
    mockup = os.path.join(case_dir, "mockup.png")
    return {"brief": os.path.join(case_dir, "brief.md"), "criteria": os.path.join(case_dir, "criteria.md"),
            "mockup": mockup if os.path.exists(mockup) else None}


def write_session(args, case_dir, run):
    """Build the sandbox and run the writer. Returns (sandbox, skill info, launcher, metrics)."""
    files = case_files(case_dir)
    env = {**os.environ, "SKILL_REF": args.skill_ref, "SKILL_VERSION": args.skill_version,
           "AB_SANDBOX_PARENT": SANDBOX_PARENT}
    made = sh([os.path.join(CLEANROOM, "make-ab-sandbox.sh"), files["brief"], "A", run], env=env)
    if made.returncode != 0:
        raise SystemExit(f"make-ab-sandbox failed: {made.stderr.strip()}")
    sandbox = os.path.join(SANDBOX_PARENT, run)
    commit, _ = open(sandbox + ".skill-ref").read().split()
    run_env = dict(os.environ)
    if args.jar:
        run_env["ZUL_WRITER_LAUNCHER_JAR"] = os.path.abspath(args.jar)
        if args.jar_version:
            run_env["ZUL_WRITER_LAUNCHER_VERSION"] = args.jar_version
    sh([os.path.join(CLEANROOM, "run-ab.sh"), sandbox, str(args.cap_minutes)], env=run_env)
    metrics = sh(["python3", os.path.join(CLEANROOM, "ab-metrics.py"), sandbox + ".out/transcript.jsonl"])
    return sandbox, {"ref": args.skill_ref, "commit": commit, "version": args.skill_version}, json.loads(metrics.stdout)


def build_entry(case, run, started, sandbox, skill, jar, metrics, evaluation):
    judge_cost = evaluation.pop("judge_cost_usd")
    writer_cost = metrics.get("cost_usd") or 0
    return {
        "case": case, "run": run, "started": started, "skill": skill,
        "launcher_jar": sha256(jar) if jar else "pinned",
        "residual_errors": evaluation.pop("residual_errors"),
        "delivery_failure": evaluation.pop("delivery_failure"),
        "functional": evaluation.pop("functional"), "visual": evaluation.pop("visual"),
        "impeccable": evaluation.pop("impeccable"),
        "cost_usd": {"writer": writer_cost, "judges": judge_cost, "total": round(writer_cost + judge_cost, 4)},
        "duration_min": metrics.get("duration_min"),
        "writer_errors_seen": metrics.get("errors_seen_while_writing"),
        "notes": {k: v for k, v in evaluation.items() if v},
        "paths": {"sandbox": sandbox, "result": sandbox + ".result.json", "func": sandbox + ".func",
                  "transcript": sandbox + ".out/transcript.jsonl"},
    }


def save_result(entry):
    with open(entry["paths"]["result"], "w", encoding="utf-8") as f:
        json.dump(entry, f, ensure_ascii=False, indent=2)


def execute_run(args, case):
    case_dir = find_case_dir(args.cases_dir, case)
    files = case_files(case_dir)
    short = case_short_id(os.path.basename(case_dir))
    run = args.run if args.run and len(args.cases) == 1 else f"{short}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    started = now()
    sandbox, skill, metrics = write_session(args, case_dir, run)
    evaluation = evaluate_delivery(sandbox, case_dir, files["brief"], files["criteria"], files["mockup"])
    entry = build_entry(short, run, started, sandbox, skill, args.jar, metrics, evaluation)
    save_result(entry)
    Ledger(args.ledger).append(entry)
    return entry


def cmd_run(args):
    args.cases = [args.case]
    print(json.dumps(execute_run(args, args.case), ensure_ascii=False, indent=2))


def cmd_pair(args):
    with concurrent.futures.ThreadPoolExecutor(len(args.cases)) as pool:  # same start, equal cache conditions (D19)
        entries = list(pool.map(lambda case: execute_run(args, case), args.cases))
    for entry in entries:
        print(json.dumps({k: entry[k] for k in ("case", "run", "residual_errors", "functional", "visual", "impeccable")},
                         ensure_ascii=False))


def cmd_rejudge(args):
    ledger = Ledger(args.ledger)
    old = next((e for e in ledger.entries() if e["run"] == args.run), None)
    if old is None:
        raise SystemExit(f"no ledger entry for run {args.run}")
    sandbox = old["paths"]["sandbox"]
    for stale in (sandbox + ".judge", sandbox + ".func"):
        sh(["rm", "-rf", stale])
    case_dir = find_case_dir(args.cases_dir, old["case"])
    files = case_files(case_dir)
    evaluation = evaluate_delivery(sandbox, case_dir, files["brief"], files["criteria"], files["mockup"])
    metrics = {"cost_usd": old["cost_usd"]["writer"], "duration_min": old["duration_min"],
               "errors_seen_while_writing": old["writer_errors_seen"]}
    entry = build_entry(old["case"], old["run"], old["started"], sandbox, old["skill"], None, metrics, evaluation)
    entry["launcher_jar"] = old["launcher_jar"]
    entry["rejudged"] = now()
    save_result(entry)
    ledger.replace(args.run, entry)
    print(json.dumps(entry, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- reports

def group_by_case(entries):
    by_case = {}
    for entry in entries:
        by_case.setdefault(entry["case"], []).append(entry)
    return by_case


def dimension_text(dim):
    if dim["stopped"]:
        return "stopped" + (" REGRESSED" if dim["regressed"] else "")
    return f"{dim['streak']} non-impr."


def status_row(case, entries, hold_outs):
    state = analyze_case(entries)
    last = entries[-1] if entries else None
    errors = "-" if not last else ("fail" if last["residual_errors"] is None else last["residual_errors"])
    functional = "-" if not last else f"err {errors}, F+V {last['functional']['pass'] + last['visual']['pass']}"
    aesthetic = "-" if not last or not last["impeccable"] else f"{last['impeccable']['score']}/{last['impeccable']['max']}"
    stopped = {"both": "case stopped", "cap": "case stopped (cap)", None: "open"}[state["stop_reason"]]
    return [case, "hold-out" if case in hold_outs else "", str(state["runs"]), functional, aesthetic,
            dimension_text(state["functional"]), dimension_text(state["aesthetic"]), stopped]


def cmd_status(args):
    by_case = group_by_case(Ledger(args.ledger).entries())
    hold_outs = hold_out_ids(args.cases_dir)
    cases = sorted(set(case_ids(args.cases_dir)) | set(by_case))
    header = ["case", "set", "runs", "last functional", "last impeccable", "functional", "aesthetic", "state"]
    rows = [header] + [status_row(c, by_case.get(c, []), hold_outs) for c in cases]
    widths = [max(len(r[i]) for r in rows) for i in range(len(header))]
    for row in rows:
        print("  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip())


def cmd_next(args):
    by_case = group_by_case(Ledger(args.ledger).entries())
    picked = suggest_next(case_ids(args.cases_dir), by_case, hold_out_ids(args.cases_dir))
    print(" ".join(picked) if picked else "no open practice case left")


# ---------------------------------------------------------------- command line

def add_run_options(parser):
    parser.add_argument("--skill-ref", required=True, help="git ref of the skill under test")
    parser.add_argument("--skill-version", required=True, help="version expected at that ref")
    parser.add_argument("--jar", help="launcher jar not yet pinned by the skill")
    parser.add_argument("--jar-version", help="the version of --jar, passed as ZUL_WRITER_LAUNCHER_VERSION")
    parser.add_argument("--run", help="run name (single run only; default <case>-<timestamp>)")
    parser.add_argument("--cap-minutes", type=int, default=30, help="writer time cap")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ledger", default=DEFAULT_LEDGER)
    common.add_argument("--cases-dir", default=DEFAULT_CASES_DIR)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", parents=[common], help="one writer run on one case")
    run.add_argument("case")
    add_run_options(run)
    run.set_defaults(func=cmd_run)
    pair = sub.add_parser("pair", parents=[common], help="several cases started at the same moment")
    pair.add_argument("cases", nargs="+")
    add_run_options(pair)
    pair.set_defaults(func=cmd_pair)
    rejudge = sub.add_parser("rejudge", parents=[common], help="func.py and both judges again on a kept delivery")
    rejudge.add_argument("run")
    rejudge.set_defaults(func=cmd_rejudge)
    sub.add_parser("status", parents=[common], help="per-case table").set_defaults(func=cmd_status)
    sub.add_parser("next", parents=[common], help="suggest the next two cases").set_defaults(func=cmd_next)
    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
