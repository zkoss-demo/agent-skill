"""Argument parsing and main(): the pipeline, one call per step."""

import argparse
import os
import re
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from _project import controller_files, is_stale, nearest_build_file, page_controllers

from . import report, text_report
from .capture import capture
from .classpath import boundary_roots_for, launcher_classpath, resolve_classpath, resolve_docroot
from .common import CONTROLLER_TIMEOUT, DEFAULT_ZK_VERSION, EXIT_LAYOUT, EXIT_OK, EXIT_RENDER_ERROR, EXIT_USAGE, LAUNCHER_VERSION, LISTENERS_SINCE, Skipped, Target, debug, debug_lines, enable_debug, is_informational
from .emit import emit, emit_clicks, emit_layout, emit_probe, emit_warnings
from .findings import emit_disabled, emit_empty, emit_hidden, emit_next_state, emit_state, literal_row_groups
from .java import find_java
from .launcher import Launcher, launcher_at_least, supports_classpath_file, zk_xml_status
from .text_report import build_summary, emit_summary, summary_text
from .launcher_jar import LauncherJar, launcher_line, resolve_launcher
from .listeners import emit_listeners, fetch_listeners, summarize_listeners
from .bindings import check_bindings, emit_bindings
from .steps import click_step, drag_step, select_step, type_step
from .replace import Variant, compile_java, copy_docroot, replace_spec, replaced_value, split
from .mockup import mockup_width, png_size
from .report import _report_spec, report_for_run, report_for_skip, report_target, screenshot_path, write_report


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse exits 2 by default, which is this script's "skipped" code.
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def parse_args(argv):
    parser = _Parser(description="Render a ZK .zul file to a PNG screenshot.")
    parser.add_argument("zul", help="the .zul file to render")
    parser.add_argument("-o", "--out", help="output PNG (default: ./<name>-preview.png)")
    parser.add_argument("--width", type=int, default=1280, help="viewport width (default: 1280)")
    parser.add_argument("--height", type=int, default=900, help="viewport height (default: 900)")
    parser.add_argument("--full-page", action="store_true", help="capture the whole scrollable page")
    parser.add_argument("--width-from", metavar="<mockup.png|jpg>",
                        help="set the viewport width from a mockup image: its pixel width, "
                             "divided by the scale a high-DPI export records (144 dpi -> 2). "
                             "Overrides --width; the SIZE: line says how the width was derived.")
    parser.add_argument("--classpath", help="os-path-separated ZK jars; skips all build-tool resolution")
    parser.add_argument("--webapp", help="docroot to serve the .zul relative to; skips docroot detection")
    parser.add_argument("--project", help="project root: where to look for pom.xml/build.gradle")
    parser.add_argument("--zk-version", default=DEFAULT_ZK_VERSION,
                        help=f"stock ZK version for the no-project fallback (default: {DEFAULT_ZK_VERSION}; "
                             "a -jakarta suffix selects the jakarta servlet variant)")
    parser.add_argument("--java", help="java executable to run the renderer (default: auto-detected JDK 17+)")
    parser.add_argument("--launcher-jar", help="local zk-preview-launcher.jar instead of the pinned download")
    # The env twin of --launcher-version, for the same callers ZUL_WRITER_LAUNCHER_JAR serves: an
    # invocation that cannot be edited. With a named jar it is the caller's claim of that build's
    # version, which is what gates --listeners, the classpath file and the zk.xml status; without
    # it a self-built jar is an unidentified build and those features are switched off.
    parser.add_argument("--launcher-version", default=os.environ.get("ZUL_WRITER_LAUNCHER_VERSION") or LAUNCHER_VERSION,
                        help=f"launcher release to download (default: $ZUL_WRITER_LAUNCHER_VERSION, else "
                             f"{LAUNCHER_VERSION}, the one this skill pins); any other version is verified "
                             "against the checksum published beside that release, not the digest pinned "
                             "here; with --launcher-jar it states that jar's version")
    parser.add_argument("--browser-channel", help="chrome | msedge | chromium (default: chrome, then msedge)")
    parser.add_argument("--timeout", type=int, default=120, help="browser phase budget in seconds (default: 120)")
    parser.add_argument("--refresh", action="store_true", help="ignore the cached classpath and re-resolve")
    parser.add_argument("--run-controllers", dest="run_controllers", action="store_true", default=False,
                        help="run the project's real Composers/ViewModels, so bound values and "
                             "model rows are the real thing. EXECUTES ARBITRARY PROJECT CODE from "
                             "the resolved classpath; off by default. A controller that fails or "
                             "hangs degrades the render to the isolated one instead of failing it.")
    parser.add_argument("--no-run-controllers", dest="run_controllers", action="store_false",
                        help="force the default isolated render (no Composer, no ViewModel)")
    parser.add_argument("--controller-timeout", type=int, default=CONTROLLER_TIMEOUT,
                        help=f"wall-clock budget for a --run-controllers render, in seconds "
                             f"(default: {CONTROLLER_TIMEOUT}); on expiry the page is rendered "
                             f"again isolated")
    parser.add_argument("--fail-on-layout", dest="fail_on_layout", action="store_true",
                        help="exit 4 when the LAYOUT block has any finding, for CI use. It's "
                             "the exit code and nothing else that changes: the findings are "
                             "reported either way, and STATUS: ok still prints.")
    parser.add_argument("--probe", action="append", default=[], metavar="<css-selector>",
                        help="report the rendered DOM for every element matching this "
                             "selector: its opening tag, its measured box and the computed "
                             "styles a layout or icon defect turns on. A ZUL id is written $id "
                             "(ZK's DOM ids are generated), optionally followed by CSS inside "
                             "it. Repeatable. Reach for "
                             "it when the image shows something is wrong but not why; it "
                             "reads the render you already have rather than costing another. "
                             "Adds a PROBE: block and nothing else.")
    parser.add_argument("--dump-dom", action="store_true",
                        help="write the post-mount DOM beside the PNG (its path with a "
                             ".dom.html suffix) and name it on a DOM: line. The whole page, "
                             "for when you do not yet know what to --probe; a data-heavy page "
                             "can run to hundreds of KB, which is why it is a file. Takes no "
                             "value -- use --out to place it.")
    parser.add_argument("--click", action="append", dest="steps", default=[], type=click_step,
                        metavar="<css-selector>",
                        help="click the first element matching this selector before the "
                             "capture, to show a tab, popup, dropdown or collapsed section the "
                             "first paint hides. Repeatable; clicks and --type run in the order "
                             "given. ZK's DOM ids are generated, so name a ZUL id as $id, "
                             "optionally followed by a CSS selector inside it: "
                             "'$cb .z-combobox-button'. Also accepted: ZUL-style selectors "
                             "('radio[label=\"Escalated\"]', '$rows > row:nth-child(2) button'), "
                             "ZK's own '@radio[label=\"Escalated\"]' and 'text=Escalated'; a miss "
                             "names locators that would match. On a live render (--run-controllers, "
                             "AU: live) a click that sends an event to the server runs its "
                             "handler and the image shows the result; otherwise it is reported "
                             "as a server event whose effect is not shown. Adds a CLICKS: "
                             "block, and the image and every block after it show the page "
                             "after the clicks.")
    parser.add_argument("--type", action="append", dest="steps", default=[], type=type_step,
                        metavar="<css-selector>=<text>",
                        help="fill an input with the text and leave it (Tab), so onChange "
                             "fires, before the capture. Split at the first '=' outside "
                             "[...] and quotes, so the text may contain '=' (the '=' of a `text=` "
                             "locator is part of it: `text=Name=Ada`). A label (`text=Name`) "
                             "stands for the field it names. Same selectors, "
                             "order and CLICKS: rows as --click. The field is read back afterwards: "
                             "`value changed` when it no longer reads what was typed (the page "
                             "discarded it), `rejected` when ZK's error box refused it.")
    parser.add_argument("--select", action="append", dest="steps", default=[], type=select_step,
                        metavar="<selector>=<item label>",
                        help="choose an item from a dropdown before the capture, as a user "
                             "does: a native <select> (selectbox, listbox mold=\"select\") takes "
                             "the option directly; a combobox or bandbox is opened and its "
                             "popup item with that label clicked. Splits at the first '=' "
                             "outside [...] and quotes (`text=Status=Resolved` is the label Status "
                             "and the item Resolved). Same selectors, order, CLICKS: rows and "
                             "read-back as --type.")
    parser.add_argument("--drag", action="append", dest="steps", default=[], type=drag_step,
                        metavar="<source>=><target>",
                        help="drag the first element matching <source> onto the first matching "
                             "<target> before the capture: mouse down on the source's centre, "
                             "move in steps, mouse up on the target's centre, which is what "
                             "ZK's draggable/droppable and onDrop react to. Splits at the first "
                             "'=>' outside [...] and quotes. Same selectors, order and CLICKS: "
                             "rows as --click.")
    parser.add_argument("--replace", action="append", default=[], type=replace_spec,
                        metavar="<project file>=<edited copy>",
                        help="render as if the project file were the edited copy, without "
                             "writing to the project: a file inside the docroot (the page, an "
                             "included page, css, an image) is swapped in a temporary copy of the "
                             "docroot; a .java source is compiled with the JDK's javac and put "
                             "first on the classpath. Repeatable. Adds a REPLACED: line, and "
                             "line numbers in the report are the copy's. Use it to try a fix "
                             "before making it, or to give a ViewModel data the sample cannot reach.")
    parser.add_argument("--listeners", action="store_true",
                        help="also list every event listener on the rendered page and what "
                             "handles it (@Listen, @command, forward, zscript, ...), with the "
                             "ones that can never run first: a @Listen selector matching "
                             "nothing, a forward to a missing target, a @command with no "
                             "method. Use it after writing a controller. Adds a LISTENERS: "
                             "block and nothing else; needs launcher 2.0.0 or later.")
    parser.add_argument("--report", type=_report_spec, metavar="json[:<path>]",
                        help="also write the whole result as one JSON object, for a caller "
                             "that parses rather than reads (default path: the PNG's, with a "
                             ".json suffix). stdout gains exactly one line, REPORT: <path>, "
                             "and nothing else changes.")
    parser.add_argument("--debug", action="store_true",
                        help="print diagnostics to stderr: the resolved classpath, every helper "
                             "command line, and the renderer's own output. stdout is unchanged.")
    parser.add_argument("--dev", action="store_true",
                        help="accepted for compatibility and ignored: this script sends no "
                             "usage ping (only validate-zul.py does).")
    args = parser.parse_args(argv)
    args.width_note = None
    if args.width_from:
        try:
            args.width, args.width_note = mockup_width(Path(args.width_from).expanduser())
        except (OSError, ValueError, struct.error) as failure:
            parser.error(f"--width-from {args.width_from}: {failure}")
    return args


# --- The pipeline --------------------------------------------------------
# One function per step of the pipeline in the module docstring, in that order.



def exit_usage(message):
    """Same exit and shape as an argparse failure (see _Parser.error)."""
    emit("STATUS", "usage-error")
    # REPORT_ZUL, not the path as typed: the field is the absolute path, while the message
    # echoes the caller's own argument back at them.
    write_report(report_for_skip(EXIT_USAGE, "usage-error", report.REPORT_ZUL, message))
    print(message, file=sys.stderr)
    raise SystemExit(EXIT_USAGE)


def locate_zul(raw_path):
    """The argument itself, before any step runs. A non-.zul file is a clean skip
    rather than a usage error: the command is well-formed, but the render server
    answers a bare 404 for anything that is not *.zul, so there is nothing to see."""
    zul = Path(raw_path).expanduser()
    if not zul.is_file():
        exit_usage(f"No such file: {zul}")
    zul = zul.resolve()
    if zul.suffix.lower() != ".zul":
        raise Skipped(f"{zul.name} is not a .zul file",
                      "pass a .zul file — this renderer cannot render other file types.")
    return zul




def resolve_request(zul: Path, args, resolved):
    """Step 2. The docroot and the request path are one step because the docroot is
    only meaningful as the thing the .zul is relativized against — and the launcher
    refuses to serve anything resolving outside it, so this is also where a .zul in
    an unrelated scratch directory is turned away."""
    if args.webapp:
        docroot, layout = Path(args.webapp).expanduser().resolve(), "explicit --webapp"
    else:
        docroot, layout = resolve_docroot(
            zul, boundary_roots_for(zul, args, resolved),
            resolved["resource_roots"], resolved["webapp_hint"])
    debug("docroot", f"{docroot}  (rule: {layout})")

    if not zul.is_relative_to(docroot):
        raise Skipped(
            f"the .zul is not inside the resolved webapp root, so the render server cannot serve it\n"
            f"    file:    {zul}\n    docroot: {docroot}  (rule: {layout})",
            f"pass --webapp {zul.parent}, or move the file under the docroot",
        )
    return docroot, layout, "/" + urllib.parse.quote(zul.relative_to(docroot).as_posix())


def render(target: Target, java: Path, jar: LauncherJar, args, warnings, controllers, layout,
           state, probes, dom, listeners, clicks, bindings):
    """Steps 5-7: the launcher lives exactly as long as the capture needs it -- and the binding
    check after it, and with --listeners the listing request too."""
    with Launcher(java, jar.path, launcher_classpath(target.resolved), target.docroot,
                  args.run_controllers, args.controller_timeout,
                  supports_classpath_file(jar.version)) as launcher:
        url = f"http://127.0.0.1:{launcher.port}{target.request_path}"
        status, details = capture(url, target.out_path, args, warnings, controllers, layout,
                                  state, probes, dom, clicks, literal_row_groups(target.zul))
        warnings.extend(launcher.notices)
        # Only for a page that rendered: an error page already names what is wrong.
        if details is None and status == 200:
            bindings.update(check_bindings(launcher.port, target.request_path, jar, args.timeout))
            # Repeated in WARNINGS: writers filter the output to LAYOUT/WARN and miss the block.
            count = len(bindings.get("problems") or [])
            if count:
                warnings.append(f"{count} binding problem{'s' if count > 1 else ''} — fix them "
                                "first; see BINDINGS:")
        if args.listeners:
            listeners.update(list_listeners(launcher.port, target, jar, args, status, details))
        return status, details


def list_listeners(port, target: Target, jar: LauncherJar, args, status, details):
    """The --listeners result: a summary, or {"skipped": why}. Never a warning and never an
    exit code: like LAYOUT, a listener problem is something to read, not a render failure."""
    if details is not None or status != 200:
        return {"skipped": "the page did not render"}
    if not launcher_at_least(jar.version, LISTENERS_SINCE):
        since = ".".join(map(str, LISTENERS_SINCE))
        return {"skipped": f"launcher {jar.version} ({jar.source}) cannot list listeners; "
                           f"that needs launcher {since} or later"}
    listing, failure = fetch_listeners(port, target.request_path, args.timeout)
    if failure:
        return {"skipped": f"the listing request failed: {failure}"}
    return {**summarize_listeners(listing, target.zul), "listing": listing}


# The three strings of the text contract (spec P0-2 item 4), keyed by the launcher's token.
CONTROLLER_LINES = {"executed": "executed",
                    "skipped": "skipped (isolated)",
                    "failed": "failed \u2192 isolated"}


def controllers_line(args, controllers, launcher: LauncherJar, warnings):
    """The `CONTROLLERS:` value, and the one warning only this function can raise.

    A launcher built before this feature accepts `--isolation off` and ignores it (its
    argument parser stores unknown keys and never reads them), so it renders isolated and
    says nothing. Silence therefore has to be reported: without this warning the reader
    would judge a dimmed placeholder page under the rules for real data, and those rules
    invert on exactly this line."""
    token = controllers.get("mode")
    if token is None:
        if args.run_controllers:
            warnings.append(
                f"--run-controllers was requested but the renderer did not report a controller "
                f"mode, so the page was rendered isolated (placeholders, no Composer): launcher "
                f"{launcher.version} ({launcher.source}) predates this feature — use a newer one")
        return CONTROLLER_LINES["skipped"]
    return CONTROLLER_LINES.get(token, token)


def report_render_error(target: Target, args, details, warnings, controllers_value, dom):
    """A real defect in the .zul — the one non-zero exit the agent should act on."""
    emit("STATUS", "render-error")
    emit("PHASE", details["phase"])
    emit("MESSAGE", details["message"] or "(no message on the error page)")
    if details["location"]:
        emit("LOCATION", details["location"])
    if details["trace"]:
        first = details["trace"].splitlines()
        emit("TRACE", first[0] + (f"  (+{len(first) - 1} more lines)" if len(first) > 1 else ""))
        debug_lines("error page trace", first)
    if target.variant:
        emit("REPLACED", replaced_value(target.variant))
    emit("CONTROLLERS", controllers_value)
    if args.steps:
        emit("CLICKS", "skipped — the error page is not your UI")
    emit("SCREENSHOT", f"{target.out_path}   [ERROR PAGE — this is not your UI]")
    if dom.get("path"):
        emit("DOM", f"{dom['path']}   [ERROR PAGE — this is not your UI]")
    # Said rather than left silent: a caller who asked for a probe and got no block would
    # read it as "nothing matched", which is a claim about their page. This is a claim
    # about ours.
    if args.probe:
        emit("PROBE", "skipped — the error page is not your UI")
    if args.listeners:
        emit("LISTENERS", "skipped — the page did not render")
    emit_warnings(warnings)
    print("NEXT: fix the .zul at the location above, then re-run this script.")
    return EXIT_RENDER_ERROR


def size_value(args, out_path: Path) -> str:
    """The SIZE: line: the viewport, how its width was chosen, and -- for a --full-page capture
    that came back exactly viewport-tall -- that nothing lies below the fold, which is what a
    vflex page always looks like: --height, not --full-page, shows more of one."""
    text = f"{args.width}x{args.height}"
    if args.width_note:
        text += f" (width {args.width_note})"
    if args.full_page:
        text += " (full page)"
        png = png_size(out_path) if Path(out_path).is_file() else None
        if png and png[1] == args.height:
            text += (" -- the capture is exactly viewport-tall: nothing below the fold. A vflex "
                     "page always is; raise --height to see more of it")
    return text


def report_success(target: Target, args, launcher: LauncherJar, warnings, controllers_value,
                   layout, state, probes, dom, listeners, clicks, bindings, summary, live_au=False):
    resolved = target.resolved
    zk_jars = [j.name for j in resolved["jars"] if re.match(r"zk-\d", j.name)]
    emit("STATUS", "ok")
    emit_summary(summary)
    emit("SCREENSHOT", target.out_path)
    # Beside SCREENSHOT: because it is the same kind of thing -- an artifact this run wrote,
    # named by its path. Both are absent from a run that did not ask for them.
    if dom.get("path"):
        emit("DOM", dom["path"])
    emit("SIZE", size_value(args, target.out_path))
    emit("DOCROOT", f"{target.variant.docroot if target.variant else target.docroot}  "
                    f"(rule: {target.layout})")
    emit("ZKXML", zk_xml_status(target.docroot, launcher, warnings,
                                      target.variant and target.variant.docroot)["note"])
    emit("CLASSPATH", f"{resolved['kind']}, {len(resolved['jars'])} jars + "
                      f"{len(resolved['output_roots'])} output roots + "
                      f"{len(resolved['resource_roots'])} resource roots")
    emit("ZK", ", ".join(zk_jars) or "unknown")
    emit("LAUNCHER", launcher_line(launcher))
    if target.variant:
        emit("REPLACED", replaced_value(target.variant))
    emit("CONTROLLERS", controllers_value)
    emit_clicks(clicks, summary_text(summary) if summary else None)
    emit_bindings(bindings)    # before LAYOUT: these are ZK's own verdicts, fixed first
    emit_layout(layout)
    emit_state(state)
    emit_hidden(state, target.zul, clicked=bool(args.steps))
    emit_disabled(state, clicked=bool(args.steps))
    emit_empty(state, clicked=bool(args.steps))
    emit_next_state(state, controllers_value, target.zul, live_au)
    emit_probe(probes)
    emit_listeners(listeners)
    emit_warnings(warnings)
    if args.fail_on_layout and any(not is_informational(f) for f in layout.get("findings") or []):
        return EXIT_LAYOUT
    return EXIT_OK


def stale_controller_warnings(zul: Path) -> list[str]:
    """A controller whose source was edited after its class was compiled renders the old
    code under --run-controllers, and the image looks like the edit did nothing."""
    build = nearest_build_file(zul.parent)
    if build is None:
        return []
    found = []
    for name in page_controllers(zul):
        source, compiled = controller_files(build.parent, name)
        if is_stale(source, compiled):
            found.append(f"{name}: {source.name} was edited after {compiled.name} was compiled, "
                         f"so this render runs the previous code — rebuild (mvn compile / "
                         f"gradle classes) and render again")
    return found


def main(argv=None):
    args = parse_args(argv)
    enable_debug(args)
    # Before locate_zul, so its exit-3 branch and every later failure can still write one.
    # Resolved even though nothing has validated it yet: a skip report whose `zul` is whatever
    # the caller happened to type is not comparable across working directories, and comparing
    # runs is what the report is for. resolve() is happy with a path that does not exist.
    report.REPORT_ZUL = Path(args.zul).expanduser().resolve()
    report.REPORT_TARGET = report_target(args, report.REPORT_ZUL)
    text_report.PATH = text_report.path_beside(screenshot_path(args, report.REPORT_ZUL))
    # No usage ping: validate-zul.py alone counts a skill run (D27 in doc/decisions.md).
    warnings = []
    controllers = {}
    # Not `layout`: Target.layout is the docroot RULE STRING printed on the DOCROOT:
    # line, and a second meaning for that name would read as correct and be wrong.
    layout_findings = {"total": 0, "findings": []}
    # Mutated in place by capture(), the same idiom as `warnings` and `layout_findings`:
    # both are properties of the render rather than of the process.
    probes, dom, state, listeners, clicks, bindings = [], {}, {}, {}, [], {}

    zul = locate_zul(args.zul)
    resolved = resolve_classpath(zul, args, warnings)                       # 1
    if args.run_controllers and not resolved["output_roots"]:
        # Said now rather than surfaced later as a ClassNotFoundException from inside the
        # render: the run still proceeds, because a page whose controller lives in a jar on
        # the classpath is legitimate.
        warnings.append("--run-controllers was requested but no compiled classes are on the "
                        "classpath — run your build first (mvn compile / gradle classes)")
    docroot, layout, request_path = resolve_request(zul, args, resolved)    # 2
    web, java_copies = [], []
    if args.replace:
        try:
            web, java_copies = split(args.replace, docroot)
        except ValueError as failure:
            exit_usage(str(failure))
    if args.run_controllers:
        # A class compiled from a --replace copy is current by construction.
        replaced = {pair.original.stem for pair in java_copies}
        warnings.extend(w for w in stale_controller_warnings(zul)
                        if w.split(":")[0].rsplit(".", 1)[-1] not in replaced)
    served, rendered, copied = docroot, zul, None
    if web:
        served, copied = copy_docroot(docroot, web)
        rendered = served / zul.relative_to(docroot)

    java = find_java(args.java)                                            # 3
    entries = [(p.original.relative_to(docroot).as_posix(), p.copy, None) for p in web]
    if java_copies:
        try:
            classes, names = compile_java(java_copies, java, launcher_classpath(resolved))
        except ValueError as failure:
            exit_usage(str(failure))
        resolved = {**resolved, "replaced_roots": [classes]}
        entries += [(name, p.copy, "compiled") for name, p in zip(names, java_copies)]
    variant = Variant(docroot, entries, copied) if args.replace else None
    target = Target(rendered, screenshot_path(args, zul), resolved, served, layout, request_path,
                    variant)

    launcher = resolve_launcher(args.launcher_jar, args.launcher_version,   # 4
                               warnings)
    status, details = render(target, java, launcher, args, warnings,       # 5-7
                             controllers, layout_findings, state, probes, dom, listeners, clicks,
                             bindings)

    # Computed once, before either report: it can append a warning of its own.
    controllers_value = controllers_line(args, controllers, launcher, warnings)
    summary = None    # a render error prints no SUMMARY: its first lines already say so
    if details is not None:
        code = report_render_error(target, args, details, warnings, controllers_value, dom)
    else:
        if status != 200:
            raise Skipped(f"the render server answered HTTP {status} for {request_path}",
                          "check that the .zul path is correct relative to the docroot")
        summary = build_summary(layout_findings, bindings, state, warnings, controllers_value,
                                target.zul, text_report.PATH, variant=bool(target.variant))
        code = report_success(target, args, launcher, warnings, controllers_value,
                             layout_findings, state, probes, dom, listeners, clicks, bindings,
                             summary, live_au=bool(controllers.get("live_au")))
    # Last, and after the exit code exists: --fail-on-layout's 4 is decided on
    # report_success's final line, and REPORT: is the only line allowed after WARNINGS.
    write_report(report_for_run(code, args, target, launcher, warnings, controllers,
                                layout_findings, state, details, probes, dom, listeners, clicks,
                                bindings, summary))
    return code
