"""--report json: the whole run as one JSON object."""

import argparse
import re
import sys
from pathlib import Path

from .common import Target, write_json_atomic
from .emit import emit
from .launcher import zk_xml_status


# --- The JSON report -----------------------------------------------------
# Everything below serializes state the pipeline already holds; it measures nothing of its
# own, so the text block and the JSON cannot disagree about a run.

REPORT_TARGET = None   # set once in main(); exits 2 and 3 happen outside it (see report_for_skip)
REPORT_ZUL = None      # the RAW zul argument, for the same two paths: nothing is resolved there


def report_target(args, zul_like: Path):
    """None when --report was not passed. `json` alone lands the file beside the PNG, which
    is the only place a caller can predict without being told. Takes the caller's own argument
    rather than the pipeline-resolved .zul: on the exit-2 and exit-3 paths nothing has been
    resolved yet, and only the stem is used, so a path that does not exist still yields a
    usable destination."""
    if not args.report:
        return None
    _, _, explicit = args.report.partition(":")
    if explicit:
        return Path(explicit).expanduser().resolve()
    return screenshot_path(args, zul_like).with_suffix(".json")


def report_skeleton():
    """Every key on every path, in the order of the text block it mirrors. A consumer must be
    able to read report["controllers"] without first branching on the exit code — that
    branching is exactly what this flag exists to remove. A key is non-null only when the work
    it describes actually happened; `zul` is the exception, because it is the request rather
    than the work, and `warnings` is always an array."""
    return {"status": None, "exitCode": None, "zul": None, "screenshot": None, "size": None,
            "docroot": None, "zkXml": None, "classpath": None, "zk": None, "launcher": None,
            "controllers": None, "clicks": None, "layout": None, "state": None, "hidden": None, "disabled": None, "empty": None, "probe": None, "listeners": None, "bindings": None, "domDump": None, "summary": None, "replaced": None,
            "warnings": [], "error": None}


def write_report(obj):
    """The one new stdout line, and it is always the last one printed. Suppressed wholesale,
    like the layout audit and the error-box read: a report that cannot be written must not
    change the exit code (0/1/2/3/4 are frozen) nor fail a render that succeeded. No REPORT:
    line therefore means no report — the diagnostic goes to stderr, where every diagnostic goes."""
    if REPORT_TARGET is None:
        return
    try:
        write_json_atomic(REPORT_TARGET, obj)     # mkdir + tmp file + os.replace, already here
    except Exception as failure:
        print(f"warning: could not write the JSON report to {REPORT_TARGET}: {failure}",
              file=sys.stderr)
        return
    emit("REPORT", REPORT_TARGET)


def report_for_run(exit_code, args, target: "Target", launcher, warnings, controllers,
                   layout, state, details, probes, dom, listeners, clicks, bindings, summary):
    """Exits 0, 1 and 4 — every one of them a render that reached the browser. Built from the
    same objects report_success/report_render_error print from, so text and JSON cannot drift.
    Called from main() and not from those two, because exit 4 is only known after the LAYOUT
    findings are counted, i.e. at report_success's last line."""
    resolved = target.resolved
    kind = resolved["kind"]
    # `cached` is not a dict key: _load_cached_classpath appends " (cached)" to `kind` and the
    # CLASSPATH: line prints it verbatim. Derived here rather than threaded through the six
    # {"kind": ...} literals, which is the smaller change and keeps one source of truth.
    suffix = " (cached)"
    cached = kind.endswith(suffix)
    report = report_skeleton()
    report.update(
        status="render-error" if details else "ok",
        exitCode=exit_code,
        zul=str(target.zul),
        # The bare path. The text line's "   [ERROR PAGE - this is not your UI]" suffix is a
        # warning to a human reader, not part of the filename.
        screenshot=str(target.out_path),
        size={"width": args.width, "height": args.height, "fullPage": bool(args.full_page)},
        docroot={"path": str(target.variant.docroot if target.variant else target.docroot),
                 "rule": target.layout},
        replaced=[{"file": shown, "copy": str(copy), "compiled": how == "compiled"}
                  for shown, copy, how in target.variant.entries] if target.variant else None,
        zkXml={k: v for k, v in zk_xml_status(target.docroot, launcher, warnings,
                                         target.variant and target.variant.docroot).items() if k != "note"},
        classpath={"source": kind[:-len(suffix)] if cached else kind, "cached": cached,
                   "jars": len(resolved["jars"]),
                   "outputRoots": len(resolved["output_roots"]),
                   "resourceRoots": len(resolved["resource_roots"])},
        zk=", ".join(j.name for j in resolved["jars"] if re.match(r"zk-\d", j.name)) or None,
        launcher={"version": launcher.version, "source": launcher.source},
        # The RAW launcher token, not the CONTROLLER_LINES presentation string. "skipped" when
        # the launcher reported no mode at all, because that is the claim the CONTROLLERS: line
        # then makes, and the warning controllers_line raised is already in `warnings`.
        # `failures` is the spec's plural key over a singular header, so 0 or 1 element: the
        # launcher reports one x-zk-preview-controller-failure and no more.
        controllers={"mode": controllers.get("mode") or "skipped",
                     "failures": [controllers["failure"]] if controllers.get("failure") else [],
                     "liveAu": bool(controllers.get("live_au"))},
        # Null when neither --click nor --type was passed; on the error page the clicks never ran, so empty.
        clicks=list(clicks) if args.steps else None,
        # The COLLECT cap (200), not the print cap (25): a JSON consumer that got the printed
        # 25 with no way to tell would be reading a silent truncation, which nothing here does.
        layout={"total": layout.get("total", 0), "findings": layout.get("findings") or []},
        # Null when the render never got to enumerate; an empty list means "asked, and this
        # page has none" — the same distinction `probe` draws, and the one that separates a
        # page with nothing collapsible from a run that never looked.
        state=({"total": state.get("total", 0), "open": state.get("open", 0),
                "items": state.get("items") or []}
               if state else None),
        # Null when the flag was not passed, which is not the same claim as "asked and found
        # nothing" -- an empty array. The text block draws the same distinction by omitting
        # the PROBE: block entirely in the first case and printing "0 matches" in the second.
        # Same null/empty distinction as `state`.
        hidden=((state.get("hidden") or {"total": 0, "items": []}) if state else None),
        disabled=((state.get("disabled") or {"total": 0, "items": []}) if state else None),
        empty=((state.get("empty") or {"total": 0, "items": []}) if state else None),
        probe=list(probes) if args.probe else None,
        # Null without --listeners; {"skipped": why} when it was asked and could not be
        # answered; otherwise every row, uncapped, plus the launcher's own listing verbatim.
        listeners=(listeners or None) if args.listeners else None,
        # Null when it was not asked (an error page); {"skipped": why} or {"error": message}
        # when it could not be answered; otherwise {"mvvm": bool, "problems": [...]} verbatim.
        bindings=bindings or None,
        domDump=dom.get("path"),
        # The SUMMARY: line as an object; null on an error page, which prints none.
        summary=summary,
        warnings=list(warnings),
    )
    if details:
        report["error"] = {"phase": details["phase"] or None,
                           "message": details["message"] or None,
                           "location": details["location"] or None,
                           "trace": details["trace"] or None}
    return report


def report_for_skip(exit_code, status, raw_zul, reason, next_step=None):
    """Exits 2 and 3, which are raised where none of the above exists: `Skipped` is caught in
    the __main__ block and locate_zul exits 3 before step 1 has run. A skipped run resolved
    nothing it can promise, so every key stays null rather than being sometimes-present -- a
    consumer that has to test for a key is back to scraping. The reason text is the payload,
    and it is the same string the PREVIEW_SKIPPED:/NEXT: lines carry, internal-error wording
    included, so grepping `error.reason` tells a crash from a clean skip exactly as grepping
    stdout does today."""
    report = report_skeleton()
    report.update(status=status, exitCode=exit_code, zul=str(raw_zul),
                  error={"reason": reason, "next": next_step})
    return report


def _report_spec(value):
    """`json` or `json:<path>`. Routed through argparse's own `type=` so a malformed value
    exits 3 with the usage block, exactly like any other bad flag (see _Parser.error) --
    which also means no report can exist for it: argparse fails before --report is a value."""
    fmt, sep, path = value.partition(":")
    if fmt != "json" or (sep and not path):
        raise argparse.ArgumentTypeError(f"expected json or json:<path>, not {value!r}")
    return value


def screenshot_path(args, zul: Path) -> Path:
    """The default lands in the *current directory*, not a temp dir: the caller is normally
    about to open this image, and a path they can see beside their work is one they can
    open, keep and delete. `-preview` in the name says it is generated, and the name is
    stable across re-renders so successive rounds overwrite one file instead of littering."""
    if args.out:
        return Path(args.out).expanduser().resolve()
    return Path.cwd() / f"{zul.stem}-preview.png"
