#!/usr/bin/env python3
"""Layer A of the zul-writer test plan: the preview-zul.py CLI contract.

Drives the purpose-built fixtures under `zulwriter-showcase/src/main/webapp/preview-fixtures/`
through the real CLI and asserts on what it prints and what it exits with. Those fixtures were
each verified by hand during the preview-launcher engagement; this script is that verification
made repeatable.

Scope is the **CLI contract** -- exit codes, the stdout blocks, the flags. The rendering engine
underneath has its own JUnit suite in the zkidea repo; this does not duplicate it.

Needs a JDK, the project's ZK jars (`mvn -f zulwriter-showcase/pom.xml compile`), a launcher jar
and a headless browser. CI runs it on Windows only (.github/workflows/preview-windows.yml, D46);
on macOS it is run locally. See tasks/zul-writer-skill-test-plan.md in the zkidea repo.

    ZUL_WRITER_LAUNCHER_JAR=/path/to/zk-preview-launcher-1.0.2.jar python3 test/run-preview-tests.py

Exit 0 = contract holds, 1 = a check failed.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "zul-writer" / "scripts" / "preview-zul.py"
WEBAPP = REPO_ROOT / "zulwriter-showcase" / "src" / "main" / "webapp"
FIXTURES = WEBAPP / "preview-fixtures"
# The success-path control. Deliberately a purpose-built fixture and never a showcase page:
# showcase pages get regenerated, and one regenerated clipped label would fail the
# "zero findings" checks for a reason that has nothing to do with the CLI contract.
# Measured clean at viewport 1280 and 1600, and 625px tall.
GOLDEN = FIXTURES / "healthy-page.zul"

# Read out of the script rather than restated here: a test that hard-codes the pinned
# version keeps passing after the pin moves, while asserting something no longer true.
# The pin lives in the preview package's shared constants, not in the entry script.
PINS = SCRIPT.parent / "preview" / "common.py"
LAUNCHER_VERSION = re.search(r'^LAUNCHER_VERSION = "([^"]+)"',
                             PINS.read_text(encoding="utf-8"), re.M).group(1)
LAUNCHER_SHA256 = re.search(r'^LAUNCHER_SHA256 = "([0-9a-f]+)"',
                            PINS.read_text(encoding="utf-8"), re.M).group(1)

# Documented order of the stdout blocks a successful render always prints, in this order.
# SUMMARY sits right after STATUS so that `head`, `tail` and most greps still show it.
# Three more are conditional and none of them belong in this spine: LAYOUT is inserted between
# CONTROLLERS and WARNINGS when the audit found something, REPORT is appended by --report, and
# WARNINGS prints only when a warning was actually raised -- which a clean run against the
# published jar no longer does.
# BINDINGS is on every rendered page: a count, "nothing to check", or why it was skipped.
BLOCK_ORDER = ["STATUS", "SUMMARY", "SCREENSHOT", "SIZE", "DOCROOT", "ZKXML", "CLASSPATH", "ZK", "LAUNCHER",
               "CONTROLLERS", "BINDINGS"]

RENDER_TIMEOUT = 300
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


# --------------------------------------------------------------------------- helpers

def cli(*args, timeout=RENDER_TIMEOUT, env=None, cwd=None):
    """Run preview-zul.py with exactly these arguments and nothing implicit."""
    child_env = None
    if env is not None:
        child_env = {**os.environ, **env}
    proc = subprocess.run([sys.executable, str(SCRIPT), *args], env=child_env,
                          capture_output=True, text=True, timeout=timeout,
                          cwd=str(cwd or REPO_ROOT))
    return proc.returncode, proc.stdout, proc.stderr


def render(zul, *extra, out_name="out.png", jar=None, timeout=RENDER_TIMEOUT, env=None,
           explicit_jar=True):
    """One render into a fresh temp path. Returns (code, stdout, stderr, png_bytes)."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / out_name
        pre = ("--launcher-jar", jar or JAR) if explicit_jar else ()
        code, out, err = cli(*pre, "--out", str(png), *extra, str(zul), timeout=timeout, env=env)
        # Read the bytes before the temp dir goes away; the caller only needs size + magic.
        blob = png.read_bytes() if png.is_file() else None
    return code, out, err, blob


def png_size(blob):
    """(width, height) from the IHDR chunk, which always starts at byte 16."""
    if not blob or not blob.startswith(PNG_MAGIC):
        return None
    return (int.from_bytes(blob[16:20], "big"), int.from_bytes(blob[20:24], "big"))


def size_line(stdout):
    """(width, height) as the SIZE: line reports the viewport actually used."""
    # A --full-page run appends " (full page)" to the line, so match the pair rather than split.
    match = re.match(r"(\d+)x(\d+)", value(stdout, "SIZE") or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def layout_entries(stdout):
    """The LAYOUT findings, as raw `rule | locator | detail` strings, without the `[prompt]` tag."""
    return [l.strip()[2:].removesuffix("  [prompt]") for l in stdout.splitlines()
            if l.startswith("  - ") and l.count("|") >= 2]


def value(stdout, key):
    """The text after `KEY: `, or None when the block is absent."""
    match = re.search(rf"^{key}: (.*)$", stdout, re.MULTILINE)
    return match.group(1).strip() if match else None


def blocks(stdout):
    """The top-level block keys in the order they were printed."""
    return re.findall(r"^([A-Z][A-Z_]*): ", stdout, re.MULTILINE)


def without_block(stdout, key):
    """stdout with one KEY: block removed -- its header and the indented lines under it. Used
    to prove a new block is purely additive: what is left has to equal a run that never asked
    for it."""
    kept, dropping = [], False
    for line in stdout.splitlines():
        if line.startswith(f"{key}: "):
            dropping = True
            continue
        if dropping and (line.startswith(" ") or not line.strip()):
            continue
        dropping = False
        kept.append(line)
    return "\n".join(kept)


def real_warnings(stdout):
    """The indented WARNINGS entries."""
    return [line.strip()[2:] for line in stdout.splitlines() if line.startswith("  - ")]


# --------------------------------------------------------------------------- checks
# Each check returns a list of failure strings; empty means it passed.

def check_usage_no_args():
    """Exit 3 is EXIT_USAGE and must not be confused with 2 (a legitimate skip)."""
    code, out, _ = cli()
    if code != 3:
        return [f"no arguments: expected exit 3 (EXIT_USAGE), got {code}"]
    return []


def check_skip_missing_jar():
    """A launcher jar that does not exist is a skip, not a ZUL defect."""
    code, out, _ = cli("--launcher-jar", "/nonexistent/none.jar", str(GOLDEN))
    fails = []
    if code != 2:
        fails.append(f"missing jar: expected exit 2, got {code}")
    if not re.search(r"^PREVIEW_SKIPPED:", out, re.MULTILINE):
        fails.append("missing jar: no PREVIEW_SKIPPED: line")
    if "internal error" in out:
        fails.append("missing jar: crashed instead of skipping cleanly")
    return fails


def check_a1_good_page():
    """A1: the golden page renders, in the documented block order, and writes a real PNG."""
    code, out, _, blob = render(GOLDEN)
    fails = []
    if code != 0:
        fails.append(f"golden page: expected exit 0, got {code}\n{out}")
    if value(out, "STATUS") != "ok":
        fails.append(f"golden page: STATUS is {value(out, 'STATUS')!r}, expected 'ok'")
    order = blocks(out)
    # WARNINGS is the one optional block a clean golden run can still produce: it appears when the
    # jar under test is not the pinned release, and vanishes when it is. Accept the spine either
    # way, and nothing else -- an unexpected LAYOUT or REPORT here is still a failure.
    if order not in (BLOCK_ORDER, BLOCK_ORDER + ["WARNINGS"]):
        fails.append(f"golden page: block order {order} != {BLOCK_ORDER} (+ optional WARNINGS)")
    if size_line(out) != (1280, 900):
        fails.append(f"golden page: default viewport is {size_line(out)}, expected (1280, 900)")
    if blob is None:
        fails.append("golden page: no PNG written")
    elif not blob.startswith(PNG_MAGIC):
        fails.append("golden page: the output file is not a PNG")
    if real_warnings(out):
        fails.append(f"golden page: unexpected warning(s): {real_warnings(out)}")
    return fails


def check_a1b_summary_counts_match_the_blocks_and_the_report_file_equals_stdout():
    """A1b: SUMMARY: counts each block that has content, and the full text lands beside the PNG.

    Writers pipe the report through head/sed/grep, so the second line has to name every later
    block and the whole report has to survive on disk as `<png stem>.report.txt`, identical to
    stdout. The fixture has layout findings, 2 hidden components and 1 empty listbox.
    """
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "page.png"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png),
                           "--webapp", str(OWN_FIXTURES), str(OWN_FIXTURES / "summary-counts.zul"))
        report_file = Path(tmp) / "page.report.txt"
        on_disk = report_file.read_text(encoding="utf-8") if report_file.is_file() else None
        expected_path = str(report_file.resolve())
    summary = value(out, "SUMMARY") or ""
    findings = int((value(out, "LAYOUT") or "0").split()[0])
    hidden = int((value(out, "HIDDEN") or "0").split()[0])
    empty = int((value(out, "EMPTY") or "0").split()[0])
    # Counts are read from the blocks themselves, so a theme that tints one more heading does
    # not break the test; the floor proves the page really exercises each block.
    if findings < 2 or hidden != 2 or empty != 1:
        fails.append(f"summary-counts: the fixture no longer produces its blocks:\n{out}")
    for expected in (f"LAYOUT {findings} (low-contrast {findings})", f"HIDDEN {hidden}",
                     f"EMPTY {empty}", f"full report: {expected_path}"):
        if expected not in summary:
            fails.append(f"summary-counts: {expected!r} not in SUMMARY: {summary!r}")
    if "WARNINGS" in summary and "WARNINGS" not in blocks(out):
        fails.append(f"summary-counts: SUMMARY names WARNINGS, the report has none: {summary!r}")
    if code != 0 or on_disk != out:
        fails.append(f"summary-counts: exit {code}; report file {'equals' if on_disk == out else 'differs from'} stdout")
    return fails


def check_a1c_clean_page_summary_says_nothing_to_fix():
    """A1c: with every block empty the line says so instead of being absent."""
    _, out, _, _ = render(GOLDEN)
    summary = value(out, "SUMMARY") or ""
    if not summary.startswith("nothing to fix measured"):
        return [f"golden page: SUMMARY is {summary!r}, expected 'nothing to fix measured …'"]
    return []


def check_a1d_skip_keeps_its_report_on_disk_too():
    """A1d: a skip that knows the PNG path still leaves `<stem>.report.txt`, equal to stdout."""
    with tempfile.TemporaryDirectory() as tmp:
        code, out, _ = cli("--launcher-jar", "/nonexistent/none.jar", "--out",
                           str(Path(tmp) / "page.png"), str(GOLDEN))
        report_file = Path(tmp) / "page.report.txt"
        on_disk = report_file.read_text(encoding="utf-8") if report_file.is_file() else None
    if code != 2 or on_disk != out or "SUMMARY" in out:
        return [f"skip: exit {code}, report file equals stdout: {on_disk == out}, "
                f"SUMMARY printed: {'SUMMARY' in out}\n{out}"]
    return []


def check_a2_render_error():
    """A2: a page that cannot parse is exit 1 with a located message.

    The PNG *is* written here, on purpose: the error page is captured too and the SCREENSHOT line
    is labelled `[ERROR PAGE ...]` so a reader cannot mistake ZK's error page for the UI
    (references/preview-guidelines.md:142). The label is the contract -- assert it, not its absence.
    """
    code, out, _, blob = render(FIXTURES / "render-error.zul")
    fails = []
    if code != 1:
        fails.append(f"render-error: expected exit 1, got {code}\n{out}")
    if value(out, "STATUS") != "render-error":
        fails.append(f"render-error: STATUS is {value(out, 'STATUS')!r}, expected 'render-error'")
    for key in ("PHASE", "MESSAGE", "LOCATION", "NEXT"):
        if value(out, key) is None:
            fails.append(f"render-error: no {key}: line")
    shot = value(out, "SCREENSHOT")
    if shot is None:
        fails.append("render-error: the error page is captured too, so SCREENSHOT: must print")
    elif "[ERROR PAGE" not in shot:
        fails.append(f"render-error: SCREENSHOT: is not labelled [ERROR PAGE ...]: {shot!r}")
    if blob is None:
        fails.append("render-error: no PNG written, but the error-page capture is deliberate")
    return fails


def check_a3_layout_findings():
    """A3: the LAYOUT block reports findings as `rule | locator | detail`."""
    code, out, _, _ = render(FIXTURES / "layout-clipping.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-clipping: expected exit 0, got {code}\n{out}")
    header = value(out, "LAYOUT")
    if header is None:
        return fails + ["layout-clipping: no LAYOUT block -- the fixture stopped producing findings"]
    if not re.fullmatch(r"\d+ findings?", header):
        fails.append(f"layout-clipping: LAYOUT header is {header!r}, expected '<n> findings'")
    entries = [l for l in out.splitlines() if l.startswith("  - ")]
    if not entries:
        fails.append("layout-clipping: LAYOUT header with no entries under it")
    for entry in entries:
        if entry.count("|") < 2:
            fails.append(f"layout-clipping: entry is not `rule | locator | detail`: {entry!r}")
    # LAYOUT is documented as sitting after BINDINGS (which follows CONTROLLERS) and before WARNINGS.
    order = blocks(out)
    if "LAYOUT" in order and order.index("LAYOUT") != order.index("BINDINGS") + 1:
        fails.append(f"layout-clipping: LAYOUT is not directly after BINDINGS: {order}")
    return fails


def check_a3_fail_on_layout():
    """A3: --fail-on-layout turns findings into exit 4, and STATUS: ok still prints."""
    code, out, _, blob = render(FIXTURES / "layout-clipping.zul", "--fail-on-layout")
    fails = []
    if code != 4:
        fails.append(f"--fail-on-layout: expected exit 4, got {code}\n{out}")
    if value(out, "STATUS") != "ok":
        fails.append("--fail-on-layout: STATUS: ok must still print on exit 4")
    if blob is None:
        fails.append("--fail-on-layout: the screenshot must still be written on exit 4")
    return fails


def check_a3b_clean_page_has_no_layout_block():
    """A3b: no findings means no LAYOUT line at all, and --fail-on-layout stays at 0."""
    code, out, _, _ = render(GOLDEN, "--fail-on-layout")
    fails = []
    if code != 0:
        fails.append(f"clean page + --fail-on-layout: expected exit 0, got {code}\n{out}")
    if value(out, "LAYOUT") is not None:
        fails.append("clean page: printed a LAYOUT block; absence is how zero findings is reported")
    return fails


def check_a4_isolated_is_the_default():
    """A4: controllers are opt-in, so an apply= page renders isolated unless asked."""
    code, out, _, _ = render(FIXTURES / "header-composer.zul")
    fails = []
    if code != 0:
        fails.append(f"header-composer (default): expected exit 0, got {code}\n{out}")
    if value(out, "CONTROLLERS") != "skipped (isolated)":
        fails.append(f"header-composer (default): CONTROLLERS is "
                     f"{value(out, 'CONTROLLERS')!r}, expected 'skipped (isolated)'")
    return fails


def check_a4_run_controllers_executes():
    """A4: --run-controllers on a compiled composer really runs it."""
    code, out, _, blob = render(FIXTURES / "header-composer.zul", "--run-controllers")
    fails = []
    if code != 0:
        fails.append(f"header-composer --run-controllers: expected exit 0, got {code}\n{out}")
    if value(out, "CONTROLLERS") != "executed":
        fails.append(f"header-composer --run-controllers: CONTROLLERS is "
                     f"{value(out, 'CONTROLLERS')!r}, expected 'executed'")
    if blob is None:
        fails.append("header-composer --run-controllers: no PNG written")
    return fails


def check_a5_failing_controller_is_not_a_zul_defect():
    """A5: a throwing composer degrades to isolated, names itself, and still exits 0."""
    code, out, _, blob = render(FIXTURES / "throwing-composer.zul", "--run-controllers")
    fails = []
    if code != 0:
        fails.append(f"throwing-composer: expected exit 0 (a controller fault is not a ZUL "
                     f"defect), got {code}\n{out}")
    controllers = value(out, "CONTROLLERS")
    if controllers is None or "failed" not in controllers or "isolated" not in controllers:
        fails.append(f"throwing-composer: CONTROLLERS is {controllers!r}, "
                     f"expected 'failed -> isolated'")
    if blob is None:
        fails.append("throwing-composer: the isolated screenshot must still be written")
    named = [w for w in real_warnings(out) if "ThrowingComposer" in w]
    if not named:
        fails.append(f"throwing-composer: no WARNINGS entry names the failing class; "
                     f"got {real_warnings(out)}")
    return fails


def check_a6_controller_budget():
    """A6: a controller that outlasts its budget is re-rendered isolated, not left hanging."""
    code, out, _, blob = render(FIXTURES / "sleeping-composer.zul", "--run-controllers",
                                "--controller-timeout", "1")
    fails = []
    if code != 0:
        fails.append(f"sleeping-composer: expected exit 0, got {code}\n{out}")
    controllers = value(out, "CONTROLLERS")
    if controllers is None or "isolated" not in controllers:
        fails.append(f"sleeping-composer: CONTROLLERS is {controllers!r}, expected a fall back "
                     f"to isolated after the budget expired")
    if controllers == "executed":
        fails.append("sleeping-composer: reported 'executed' despite a 1s budget")
    if blob is None:
        fails.append("sleeping-composer: no PNG written after the fall back")
    return fails


def check_a7_missing_controller_class():
    """A7: a controller class absent from the classpath is a controller fault, not a ZUL defect."""
    code, out, _, blob = render(FIXTURES / "uncompiled-composer.zul", "--run-controllers")
    fails = []
    if code != 0:
        fails.append(f"uncompiled-composer: expected exit 0, got {code}\n{out}")
    controllers = value(out, "CONTROLLERS")
    if controllers is None or "isolated" not in controllers:
        fails.append(f"uncompiled-composer: CONTROLLERS is {controllers!r}, expected isolated")
    if blob is None:
        fails.append("uncompiled-composer: no PNG written")
    if not [w for w in real_warnings(out) if "NeverCompiledComposer" in w]:
        fails.append(f"uncompiled-composer: no WARNINGS entry names the missing class; "
                     f"got {real_warnings(out)}")
    return fails


def check_a8_width_is_honoured_verbatim():
    """A8: --width is honoured as given, and SIZE: reports the viewport actually used.

    Deliberately NOT a clamp test: nothing clamps, and nothing ever promised to. SKILL.md advises
    the agent on which width to *choose* and now gives the reason -- a very narrow render
    manufactures clipped-text findings the same markup does not produce at desktop width -- but the
    script honours whatever it is handed. Measured on the golden page: 800 renders clean, 400
    produces 10 clipped-text findings, and both report their own width on the SIZE: line. 1600 is
    the realistic case here, a 1600px mockup.
    """
    code, out, _, _ = render(GOLDEN, "--width", "1600")
    fails = []
    if code != 0:
        fails.append(f"--width 1600: expected exit 0, got {code}\n{out}")
    size = size_line(out)
    if size is None:
        fails.append("--width 1600: no parsable SIZE: line")
    elif size[0] != 1600:
        fails.append(f"--width 1600: SIZE: reports width {size[0]}, expected 1600")
    return fails


def check_a8b_width_from_a_retina_mockup():
    """A8b: --width-from divides a high-DPI mockup's pixel width by its recorded scale."""
    sys.path.insert(0, str(REPO_ROOT / "test"))
    from importlib import import_module
    mockups = import_module("run-mockup-tests")
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        mock = Path(tmp) / "mock.png"
        mock.write_bytes(mockups.png(2880, 10, dpi=144))
        code, out, _, _ = render(GOLDEN, "--width-from", str(mock))
    size = size_line(out)
    if code != 0 or size is None or size[0] != 1440:
        fails.append(f"--width-from 2880px@144dpi: exit {code}, SIZE {value(out, 'SIZE')}")
    elif "divided by 2" not in (value(out, "SIZE") or ""):
        fails.append(f"--width-from: SIZE: does not say how the width was derived: "
                     f"{value(out, 'SIZE')}")
    return fails


def check_a9_full_page_never_resizes_the_viewport():
    """A9: --full-page stitches a taller PNG but leaves the viewport alone.

    Both halves are asserted against the run's own SIZE: line rather than against a hard-coded
    height, so neither depends on how tall the golden page happens to be today. A short page
    coming back exactly viewport-tall is the documented "flex-sized, not truncated" signal.
    """
    fails = []

    # A page far shorter than the viewport: the capture cannot exceed it.
    code, out, _, blob = render(FIXTURES / "include-bound-src.zul", "--full-page")
    size, png = size_line(out), png_size(blob)
    if code != 0 or size is None or png is None:
        fails.append(f"short page --full-page: exit {code}, SIZE {size}, PNG {png}")
    elif png[1] != size[1]:
        fails.append(f"short page --full-page: PNG is {png[1]}px tall but the viewport is "
                     f"{size[1]}px; a page with nothing below the fold must match it")
    elif "nothing below the fold" not in (value(out, "SIZE") or ""):
        fails.append(f"short page --full-page: SIZE: does not say the capture is viewport-tall: "
                     f"{value(out, 'SIZE')}")

    # A real page against a deliberately short viewport: the capture must grow past it.
    code, out, _, blob = render(GOLDEN, "--full-page", "--height", "300")
    size, png = size_line(out), png_size(blob)
    if code != 0 or size is None or png is None:
        fails.append(f"long page --full-page: exit {code}, SIZE {size}, PNG {png}")
    else:
        if png[1] <= size[1]:
            fails.append(f"long page --full-page: PNG is {png[1]}px tall, viewport {size[1]}px; "
                         f"--full-page did not stitch past the fold")
        if size[1] != 300:
            fails.append(f"long page: SIZE: reports height {size[1]}, expected the requested 300 "
                         f"-- --full-page must not resize the browsing context")
    return fails


def check_a10_literal_include_is_resolved():
    """A10: a constant-literal bound src is included for real (issue #69, commit 9b81416).

    The fragment carries `label#includeProbe`, which clips on purpose, so the layout audit names
    it in a locator whenever the fragment is really in the DOM. That is the only DOM evidence the
    CLI can give; it does mean this check leans on the layout audit, which A3 covers separately.
    """
    code, out, _, _ = render(FIXTURES / "include-literal-src.zul")
    fails = []
    if code != 0:
        fails.append(f"include-literal-src: expected exit 0, got {code}\n{out}")
    if not [e for e in layout_entries(out) if "label#includeProbe" in e]:
        fails.append(f"include-literal-src: the fragment was not included -- no finding located "
                     f"at label#includeProbe. Entries: {layout_entries(out)}")
    return fails


def check_a10_bound_include_is_a_silent_gap():
    """A10: isolated, a ViewModel-supplied src leaves a silent gap -- and that is not a defect.

    Nothing may be invented here: no error, no warning, and no layout finding. An agent that sees
    a failure signal on this page is being told to "fix" a page that is already correct.
    """
    code, out, _, blob = render(FIXTURES / "include-bound-src.zul")
    fails = []
    if code != 0:
        fails.append(f"include-bound-src: expected exit 0, got {code}\n{out}")
    if value(out, "CONTROLLERS") != "skipped (isolated)":
        fails.append(f"include-bound-src: CONTROLLERS is {value(out, 'CONTROLLERS')!r}")
    if [e for e in layout_entries(out) if "label#includeProbe" in e]:
        fails.append("include-bound-src: the fragment rendered without the ViewModel running")
    if value(out, "LAYOUT") is not None:
        fails.append(f"include-bound-src: a gap must not produce a LAYOUT finding; "
                     f"got {layout_entries(out)}")
    if real_warnings(out):
        fails.append(f"include-bound-src: a gap must not warn; got {real_warnings(out)}")
    if blob is None:
        fails.append("include-bound-src: no PNG written")
    return fails


def check_a10_mode_inversion():
    """A10: the same page, with controllers on, includes the fragment for real."""
    code, out, _, _ = render(FIXTURES / "include-bound-src.zul", "--run-controllers")
    fails = []
    if code != 0:
        fails.append(f"include-bound-src --run-controllers: expected exit 0, got {code}\n{out}")
    if value(out, "CONTROLLERS") != "executed":
        fails.append(f"include-bound-src --run-controllers: CONTROLLERS is "
                     f"{value(out, 'CONTROLLERS')!r}, expected 'executed'")
    if not [e for e in layout_entries(out) if "label#includeProbe" in e]:
        fails.append(f"include-bound-src --run-controllers: the ViewModel ran but the fragment "
                     f"is absent. Entries: {layout_entries(out)}")
    return fails


def check_a11_json_report_agrees_with_stdout():
    """A11: --report adds exactly one line to stdout, and the JSON cannot disagree with it.

    Both runs must share one --out path. Give them separate temp dirs and the SCREENSHOT: lines
    differ on their own, which looks exactly like the contract being broken -- the implementation
    log's "byte-identical, modulo the --out path" caveat is load-bearing here.
    """
    import json
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "out.png"
        report = Path(tmp) / "r.json"
        fixture = str(FIXTURES / "layout-clipping.zul")

        plain_code, plain_out, _ = cli("--launcher-jar", JAR, "--out", str(png), fixture)
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png),
                           "--report", f"json:{report}", fixture)

        if code != plain_code:
            fails.append(f"--report changed the exit code: {plain_code} -> {code}")
        if value(out, "REPORT") is None:
            fails.append("--report: no REPORT: line on stdout")
        stripped = "\n".join(l for l in out.splitlines() if not l.startswith("REPORT: "))
        if stripped.strip() != plain_out.strip():
            fails.append("--report changed stdout beyond adding the REPORT: line")
        if not report.is_file():
            return fails + ["--report: the JSON file was not written"]
        try:
            data = json.loads(report.read_text())
        except Exception as exc:
            return fails + [f"--report: the JSON does not parse: {exc}"]
        header = value(out, "LAYOUT") or ""
        printed = int(header.split()[0]) if header[:1].isdigit() else None
        total = (data.get("layout") or {}).get("total")
        if printed is None:
            fails.append("--report: the fixture printed no LAYOUT header to cross-check against")
        elif total != printed:
            fails.append(f"--report: layout.total is {total} but the LAYOUT: header says {printed}")
    return fails


def check_a14_default_out_is_the_cwd():
    """With no --out the PNG lands in the *current directory* as <name>-preview.png. Run from a
    disposable cwd, not the repo: that both proves the path follows the caller and keeps the
    suite from leaving images behind."""
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        # resolve(): on macOS the temp dir is a symlink, and the script reports Path.cwd(),
        # which is the real path.
        expected = Path(tmp).resolve() / f"{GOLDEN.stem}-preview.png"
        code, out, _ = cli("--launcher-jar", JAR, str(GOLDEN), cwd=tmp)
        if code != 0:
            fails.append(f"default out: expected exit 0, got {code}\n{out}")
        # samefile(): Windows may spell the same temp dir as RUNNER~1 or runneradmin.
        shot = value(out, "SCREENSHOT") or ""
        if not (Path(shot).is_file() and expected.is_file() and os.path.samefile(shot, expected)):
            fails.append(f"default out: SCREENSHOT is {value(out, 'SCREENSHOT')!r}, "
                         f"expected {str(expected)!r}")
        if not expected.is_file():
            fails.append(f"default out: no PNG at {expected}; cwd held {[p.name for p in Path(tmp).iterdir()]}")
        elif expected.read_bytes()[:8] != PNG_MAGIC:
            fails.append(f"default out: {expected.name} is not a PNG")
    return fails


def check_a13_launcher_precedence():
    """A13: --launcher-jar wins over the environment, and the LAUNCHER: line says which won."""
    fails = []

    # Environment pointing somewhere useless must not beat an explicit flag.
    code, out, _, _ = render(GOLDEN, env={"ZUL_WRITER_LAUNCHER_JAR": "/nonexistent/none.jar"})
    if code != 0:
        fails.append(f"--launcher-jar over a bad env var: expected exit 0, got {code}\n{out}")
    launcher = value(out, "LAUNCHER") or ""
    if "--launcher-jar" not in launcher:
        fails.append(f"LAUNCHER: does not name the flag as the source: {launcher!r}")

    # With no flag, the environment is what gets used -- and is named as such.
    code, out, _, _ = render(GOLDEN, explicit_jar=False,
                             env={"ZUL_WRITER_LAUNCHER_JAR": JAR})
    if code != 0:
        fails.append(f"env-var launcher: expected exit 0, got {code}\n{out}")
    launcher = value(out, "LAUNCHER") or ""
    if "ZUL_WRITER_LAUNCHER_JAR" not in launcher:
        fails.append(f"LAUNCHER: does not name the env var as the source: {launcher!r}")
    return fails


def check_a15_every_clipping_ancestor_is_measured():
    """A15: text is measured against every clipping ancestor, not only the nearest one.

    The regression sample for a false negative that mattered. A roomy `overflow:hidden` box
    nested inside a narrow one made plainly cut text measure as fitting, so the LAYOUT block --
    which the skill tells the agent to trust as the browser's own measurement rather than an
    opinion -- stayed silent about a label with a letter missing. What a text run is visible
    inside is the intersection of its clipping ancestors, not the first one found walking up.
    """
    code, out, _, _ = render(FIXTURES / "layout-nested-clip.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-nested-clip: expected exit 0, got {code}\n{out}")
    entries = layout_entries(out)
    nested = [e for e in entries if "Clipped by the outer box" in e]
    if not nested:
        fails.append("layout-nested-clip: the outer-clipper case produced no finding -- only the "
                     f"nearest clipping ancestor is being measured again:\n{entries}")
    elif not nested[0].startswith("clipped-text"):
        fails.append(f"layout-nested-clip: expected clipped-text, got {nested[0]!r}")
    # The negative control shares the page, so a rule that fires on everything fails here too.
    if any("This one fits" in e for e in entries):
        fails.append(f"layout-nested-clip: reported a text run that fits its box:\n{entries}")
    return fails


def check_a35_an_ellipsis_box_is_measured_at_its_content_edge():
    """A35: text-overflow: ellipsis elides at the content edge, so that is where text is cut.

    overflow: hidden clips at the padding edge, and the audit measured every box there. A ZK 11
    grid header is an ellipsis box with side padding: "Line No." drew as "Lin..." at 70px and was
    reported as 1px past its box, and drew as "Line ..." at 85px and was not reported at all. In
    the A/B pilot that cost a render: the page looked clean by the list and cut in the image.
    Case B is the control the padding-box rule exists for: without an ellipsis the same text
    runs into the padding and stays readable, as a ZK 10 header shows it.
    """
    code, out, _, _ = render(FIXTURES / "layout-ellipsis.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-ellipsis: expected exit 0, got {code}\n{out}")
    entries = layout_entries(out)
    if not any(e.startswith("clipped-text") and "Elided at edge" in e for e in entries):
        fails.append("layout-ellipsis: text elided inside the padding was not reported -- the "
                     f"ellipsis box is being measured at its padding edge again:\n{entries}")
    if any("Into padding" in e or "has room" in e for e in entries):
        fails.append(f"layout-ellipsis: reported text that is drawn in full:\n{entries}")
    return fails


def check_a65_a_cut_placeholder_is_clipped_text():
    """A65: an empty input whose placeholder does not fit is reported as clipped-text.

    A placeholder is an attribute, not a text node, so the rule that measures text never saw it:
    an evaluation page cut "Search by name, code or city" to half a sentence and LAYOUT stayed
    empty. The wide input and the one holding a value (placeholder not drawn) stay silent.
    """
    code, out, _, _ = render(FIXTURES / "layout-placeholder.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-placeholder: expected exit 0, got {code}\n{out}")
    cut = [e for e in layout_entries(out) if e.startswith("clipped-text") and "placeholder" in e]
    if len(cut) != 1:
        fails.append(f"layout-placeholder: expected one cut placeholder (the 120px empty input), got:\n"
                     f"{layout_entries(out)}")
    return fails


def check_a68_cut_binding_placeholder_is_marked_and_not_judged_for_contrast():
    """A68: in an isolated render a cut bound label says "placeholder text"; static text is not.

    An isolated render shows a binding's expression where its value would be, in the launcher's
    grey. A cut expression says little about the real value, and the grey is not the page's
    colour, yet both used to be reported as defects. Launcher 2.2.0 marks each placeholder's
    component with data-zkpreview-placeholder. The static label sits in a container whose title is
    bound, so it is inside a marker too: it must stay a plain clipped-text line.
    """
    code, out, _, _ = render(FIXTURES / "layout-binding-placeholder.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-binding-placeholder: expected exit 0, got {code}\n{out}")
    entries = layout_entries(out)
    cut = [e for e in entries if e.startswith("clipped-text")]
    noted = [e for e in cut if "placeholder text" in e]
    if len(cut) != 2 or len(noted) != 1 or "customerDisplayName" not in noted[0]:
        fails.append(f"layout-binding-placeholder: expected two clipped-text lines, only the bound "
                     f"label's marked as placeholder text, got:\n{entries}")
    if any(e.startswith("low-contrast") for e in entries):
        fails.append(f"layout-binding-placeholder: the launcher's placeholder grey was judged for "
                     f"contrast:\n{entries}")
    return fails


def _docroot_listing():
    return sorted((p.relative_to(WEBAPP).as_posix(), p.stat().st_mtime_ns)
                  for p in WEBAPP.rglob("*") if p.is_file())


def check_a66_replace_swaps_a_docroot_file_without_touching_the_project():
    """A66: --replace of an included page renders the edited copy in its place.

    The host page includes include-fragment.zul, whose label is cut on purpose (clipped-text).
    A copy that widens the label must make that finding go away, which proves the include read
    the copy and not the original; the copy is served from a temporary docroot, so the project's
    docroot gains and changes nothing, and the run says it was a variant.
    """
    fragment = FIXTURES / "include-fragment.zul"
    before = _docroot_listing()
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "wide-fragment.zul"
        copy.write_text(fragment.read_text(encoding="utf-8").replace('width="40px"', 'width="900px"'),
                        encoding="utf-8")
        code, out, _, _ = render(FIXTURES / "include-literal-src.zul",
                                 "--replace", f"{fragment}={copy}")
    fails = [] if code == 0 else [f"replace web: expected exit 0, got {code}\n{out}"]
    if any("includeProbe" in e for e in layout_entries(out)):
        fails.append(f"replace web: the original fragment was included, not the copy:\n{out}")
    replaced = value(out, "REPLACED") or ""
    if not replaced.startswith("preview-fixtures/include-fragment.zul ← ") or "variant render" not in replaced:
        fails.append(f"replace web: REPLACED line is {replaced!r}")
    if not (value(out, "SUMMARY") or "").startswith("variant render"):
        fails.append(f"replace web: SUMMARY does not say variant render: {value(out, 'SUMMARY')!r}")
    if not (value(out, "DOCROOT") or "").startswith(str(WEBAPP)):
        fails.append(f"replace web: DOCROOT should name the project's docroot: {value(out, 'DOCROOT')!r}")
    if _docroot_listing() != before:
        fails.append("replace web: the project's docroot changed")
    return fails


def check_a67_replace_compiles_a_java_copy_ahead_of_the_project_class():
    """A67: --replace of a controller's source compiles the copy and runs it instead.

    Also the two refusals: a copy that does not compile, and a file that is neither in the
    docroot nor a .java source, are usage errors (exit 3) that name the cause.
    """
    source = WEBAPP.parent / "java" / "zwriter" / "previewfixtures" / "HeaderComposer.java"
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "Edited.java"
        copy.write_text(source.read_text(encoding="utf-8").replace(
            '"composer saw UA=[" + ua + "]"', '"variant composer ran"'), encoding="utf-8")
        report_path, png = Path(tmp) / "r.json", Path(tmp) / "o.png"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--run-controllers",
                           "--replace", f"{source}={copy}", "--dump-dom",
                           "--report", f"json:{report_path}", str(FIXTURES / "header-composer.zul"))
        data = json.loads(report_path.read_text()) if report_path.is_file() else {}
        dom = png.with_suffix(".dom.html")
        if code != 0 or value(out, "CONTROLLERS") != "executed":
            fails.append(f"replace java: expected exit 0 and executed, got {code}\n{out}")
        if not dom.is_file() or "variant composer ran" not in dom.read_text(encoding="utf-8"):
            fails.append(f"replace java: the label does not show the copy's text:\n{out}")
        if data.get("replaced") != [{"file": "zwriter/previewfixtures/HeaderComposer.java",
                                     "copy": str(copy.resolve()), "compiled": True}]:
            fails.append(f"replace java: JSON replaced is {data.get('replaced')!r}")

        broken = Path(tmp) / "Broken.java"
        broken.write_text("package zwriter.previewfixtures;\npublic class HeaderComposer { int x = ; }\n",
                          encoding="utf-8")
        code, out, err, _ = render(FIXTURES / "header-composer.zul", "--replace", f"{source}={broken}")
        if code != 3 or "javac could not compile" not in err or str(broken.resolve()) not in err:
            fails.append(f"replace java: a broken copy should exit 3 naming the copy, got {code}\n{err}")

        pom = WEBAPP.parent.parent.parent / "pom.xml"
        other = Path(tmp) / "pom.xml"
        other.write_text(pom.read_text(encoding="utf-8"), encoding="utf-8")
        code, out, err, _ = render(FIXTURES / "header-composer.zul", "--replace", f"{pom}={other}")
        if code != 3 or "only a file inside the docroot" not in err:
            fails.append(f"replace: a file outside the docroot should exit 3, got {code}\n{err}")
    return fails


def check_a16_escapes_parent_needs_something_to_lose():
    """A16: escapes-parent reports content the reader loses, not a bare box edge.

    Three status bars differing only in the height of the box that clips them. Each is sized
    `height:100%` with vertical padding under `content-box`, so its box is always the parent plus
    the padding: the overflow figure is the same number at every parent height, and growing the
    parent -- the one move the message invites -- can never change it. Nothing renders in the
    strip that gets cut. The fourth block spills a painted box for real and must keep reporting,
    which is what separates fixing the rule from switching it off.
    """
    code, out, _, _ = render(FIXTURES / "layout-escapes-parent.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-escapes-parent: expected exit 0, got {code}\n{out}")
    entries = layout_entries(out)
    for bar in ("sb34", "sb52", "sb64"):
        if any(bar in e for e in entries):
            fails.append(f"layout-escapes-parent: {bar} reported an overflow with nothing rendered "
                         f"in the strip that gets clipped:\n{entries}")
    spill = [e for e in entries if "div.spill" in e]
    if not spill:
        fails.append("layout-escapes-parent: the genuine overflow stopped being reported -- the "
                     f"rule was turned off rather than corrected:\n{entries}")
    elif not spill[0].startswith("escapes-parent"):
        fails.append(f"layout-escapes-parent: expected escapes-parent, got {spill[0]!r}")
    return fails


def check_a17_capture_of_an_animated_page_is_reproducible():
    """A17: two captures of a page with a JS-driven animation are byte-identical.

    A chart left on its default entry animation. Playwright's `animations="disabled"` covers CSS
    animations and transitions and nothing else, and a charting library draws its entry animation
    from requestAnimationFrame onto SVG attributes -- so none of the waits before the capture
    used to promise the page had stopped moving. Two renders, same bytes, is that promise.
    """
    fails = []
    first_code, first_out, _, first = render(FIXTURES / "chart-animation.zul", "--run-controllers")
    second_code, second_out, _, second = render(FIXTURES / "chart-animation.zul", "--run-controllers")
    for tag, code, out in (("first", first_code, first_out), ("second", second_code, second_out)):
        if code != 0:
            fails.append(f"chart-animation ({tag}): expected exit 0, got {code}\n{out}")
    if first is None or second is None:
        return fails + ["chart-animation: a capture produced no PNG"]
    if first != second:
        fails.append(f"chart-animation: two captures differ ({len(first)} vs {len(second)} bytes) "
                     "-- the page was still moving when at least one of them was taken")
    return fails


def check_a18_zk_engine_is_recognised_on_a_busy_page():
    """A18: a page whose main thread is saturated is still recognised as a ZK page.

    The regression sample for a check that asked the wrong thing. "Is window.zk defined within
    5s?" was evaluated on the page's own main thread, and on a page holding one div and one chart
    that thread is blocked for 4.6s straight by mounting plus chart construction -- so the check
    expired and declared "no ZK content" about a page that had been fully mounted for seconds,
    then skipped the mount wait and captured whatever was on screen. Measured on this fixture:
    zk.wpd finished downloading at 499ms and window.zk existed at 2.5s, so nothing about it was
    ever slow to load.

    Whether a page has a ZK client engine is now read from the HTML the server sent, which needs
    no main thread and cannot be starved. Both halves are asserted, because a check that answered
    "yes, ZK" for everything would pass the first half alone.
    """
    fails = []
    _, _, busy_err, _ = render(FIXTURES / "chart-animation.zul", "--run-controllers", "--debug")
    if "zk client engine: mounted" not in busy_err:
        fails.append("chart-animation: the ZK client engine was not recognised on a page whose "
                     "main thread is busy -- the detection is back on a clock")
    _, _, plain_err, _ = render(FIXTURES / "render-error.zul", "--debug")
    if "loads nothing from /zkau/" not in plain_err:
        fails.append("render-error: a page with no ZK client engine was not identified as one, "
                     "so every non-ZK page now waits out the full mount budget")
    return fails


def check_a19_probe_is_additive_and_reports_the_dom():
    """A19: --probe adds a PROBE: block and changes nothing else; a selector that matches
    nothing still gets a line, and a malformed one is the caller's typo, not a failed render."""
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "out.png"
        fixture = str(FIXTURES / "icon-carrier.zul")

        plain_code, plain_out, _ = cli("--launcher-jar", JAR, "--out", str(png), fixture)
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png),
                           "--probe", '[class*="z-icon-bell"]', "--probe", ".nothing-here",
                           fixture)

    if code != plain_code:
        fails.append(f"--probe changed the exit code: {plain_code} -> {code}")
    if without_block(out, "PROBE").strip() != plain_out.strip():
        fails.append("--probe changed stdout beyond adding the PROBE: block")
    if value(plain_out, "PROBE") is not None:
        fails.append("a run without --probe printed a PROBE block; absence is the contract")
    header = value(out, "PROBE") or ""
    if not header.startswith("2 selectors, 4 matches"):
        fails.append(f"--probe: expected '2 selectors, 4 matches', got {header!r}")
    if "  .nothing-here  —  0 matches" not in out:
        fails.append("--probe: a selector that matched nothing lost its line; "
                     "'0 matches' is an answer and silence is not")
    for needed in ("box ", "display ", "font-family ", "::before content "):
        if needed not in out:
            fails.append(f"--probe: the block carries no {needed.strip()!r} -- markup alone "
                         "does not answer why an element looks wrong")

    # A bad selector must cost the caller nothing but the answer to that one selector.
    bad_code, bad_out, _, blob = render(GOLDEN, "--probe", "a b (((")
    if bad_code != 0:
        fails.append(f"malformed --probe selector: expected exit 0, got {bad_code}\n{bad_out}")
    if blob is None:
        fails.append("malformed --probe selector: the render lost its PNG")
    if "not a usable selector" not in bad_out:
        fails.append("malformed --probe selector: no reason printed")
    return fails


def check_a19c_probe_resolves_a_zul_id():
    """A19c: a ZUL id never reaches the DOM, so `label#lbl` -- the shape a LAYOUT locator takes --
    matches nothing and must say how to write it, while `$lbl` and `$cb <css>` reach the widget."""
    with tempfile.TemporaryDirectory() as tmp:
        report_path = Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(Path(tmp) / "o.png"),
                           "--report", f"json:{report_path}", "--probe", "label#lbl",
                           "--probe", "$lbl", "--probe", "$cb .z-combobox-button",
                           str(FIXTURES / "click-client-side.zul"))
        data = json.loads(report_path.read_text()) if report_path.is_file() else {}
    fails = [] if code == 0 else [f"probe $id: expected exit 0, got {code}\n{out}"]
    totals = {p["selector"]: p.get("total") for p in data.get("probe") or []}
    expected = {"label#lbl": 0, "$lbl": 1, "$cb .z-combobox-button": 1}
    if totals != expected:
        fails.append(f"probe $id: expected {expected}, got {totals}")
    if "a ZUL id is written $lbl, not label#lbl" not in out:
        fails.append(f"probe $id: the 0-match line does not offer $lbl:\n{out}")
    return fails


def check_a19b_probe_pins_the_icon_carrier_rule():
    """A19b: the fact --probe exists to deliver. All four carriers ask for the SAME ::before
    glyph; only the <label> misses the icon font. Asserting the glyph is EQUAL and the font
    differs is what makes this load-bearing: a probe that reported markup alone would show
    four elements carrying z-icon-bell and prove nothing."""
    import json
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        png, report = Path(tmp) / "out.png", Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png),
                           "--probe", ".z-label", "--probe", ".z-span",
                           "--report", f"json:{report}", str(FIXTURES / "icon-carrier.zul"))
        if code != 0:
            return [f"icon-carrier: expected exit 0, got {code}\n{out}"]
        if not report.is_file():
            return ["icon-carrier: no JSON report to read the probe out of"]
        data = json.loads(report.read_text())

    found = {p["selector"]: p for p in (data.get("probe") or [])}
    label, span = found.get(".z-label"), found.get(".z-span")
    if not (label and span and label["elements"] and span["elements"]):
        return fails + ["icon-carrier: the probe did not reach both carriers"]
    label, span = label["elements"][0], span["elements"][0]

    if (label.get("before") or {}).get("content") != (span.get("before") or {}).get("content"):
        fails.append("icon-carrier: the two carriers no longer request the same glyph, so this "
                     "fixture has stopped pinning what it was written for")
    if "ZK85Icons" in label["styles"]["fontFamily"]:
        fails.append("icon-carrier: <label> now gets the icon font -- if ZK fixed this, delete "
                     "the rule from ui-to-component-mapping.md too")
    if "ZK85Icons" not in span["styles"]["fontFamily"]:
        fails.append("icon-carrier: <span> lost the icon font, so the comparison proves nothing")
    return fails


def check_a20_dump_dom_writes_a_file_and_names_it():
    """A20: --dump-dom writes the post-mount DOM beside the PNG and names it on a DOM: line.
    On the error page it is written and LABELLED, exactly as SCREENSHOT: is -- that markup is
    what a reader chasing an error page wants, but it is not their UI."""
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "out.png"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--dump-dom", str(GOLDEN))
        dump = png.with_suffix(".dom.html")
        if code != 0:
            fails.append(f"--dump-dom: expected exit 0, got {code}\n{out}")
        if not dump.is_file():
            fails.append(f"--dump-dom: nothing written to the default path {dump}")
        elif dump.stat().st_size == 0:
            fails.append("--dump-dom: wrote an empty file")
        elif "z-label" not in dump.read_text():
            fails.append("--dump-dom: the file is not the post-mount DOM -- no ZK class names "
                         "in it, which is what the served bootstrap response looks like")
        # Compared resolved, not literally: tempfile hands out /var/folders/... on macOS and
        # the script resolves --out, which is the same directory through /private/var.
        printed = value(out, "DOM")
        if printed is None or Path(printed).resolve() != dump.resolve():
            fails.append(f"--dump-dom: the DOM: line says {printed!r}, not {dump}")
        if not png.is_file():
            fails.append("--dump-dom: the render lost its PNG")

    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "err.png"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--dump-dom", "--probe",
                           "div", str(FIXTURES / "render-error.zul"))
        if code != 1:
            fails.append(f"--dump-dom on the error page: expected exit 1, got {code}")
        if "ERROR PAGE" not in (value(out, "DOM") or ""):
            fails.append("--dump-dom on the error page: the DOM: line is not labelled, so a "
                         "reader would take the launcher's own markup for their page")
        if "skipped" not in (value(out, "PROBE") or ""):
            fails.append("--probe on the error page: silence would read as 'nothing matched', "
                         "which is a claim about the user's page rather than ours")
    return fails

def check_a21_a_broken_icon_is_measured_not_guessed():
    """A21: icon-not-rendered fires on the carrier that misses the icon font, and only on it.

    Four carriers of the SAME class, so all four request the same ::before glyph and only the
    <label> resolves a font stack that cannot draw it. That makes the fixture its own negative
    control: a rule that reports all four has detected nothing, and a rule that reports none has
    been switched off. The three empty boxes this covers were misdiagnosed three separate ways
    during the zul-writer evaluation -- and one page shipped with every icon on it blank --
    which is why the finding has to carry the measurement rather than a suspicion.
    """
    code, out, _, _ = render(FIXTURES / "icon-carrier.zul")
    fails = []
    if code != 0:
        fails.append(f"icon-carrier: expected exit 0, got {code}\n{out}")
    icons = [e for e in layout_entries(out) if e.startswith("icon-not-rendered")]
    if len(icons) != 1:
        fails.append(f"icon-carrier: expected exactly one icon-not-rendered finding, got "
                     f"{len(icons)}:\n{icons}")
    elif "label" not in icons[0]:
        fails.append(f"icon-carrier: the finding does not name the label carrier: {icons[0]!r}")
    elif "U+F0F3" not in icons[0]:
        fails.append(f"icon-carrier: the finding carries no codepoint measurement: {icons[0]!r}")
    for working in ("span", "div", "btn"):
        if any(e.startswith("icon-not-rendered") and working in e for e in layout_entries(out)):
            fails.append(f"icon-carrier: reported {working}, whose icon draws correctly -- the "
                         f"rule is firing on the class, not on the resolved font")
    return fails


def check_a21b_a_blank_icon_is_caught_when_the_font_stack_is_right():
    """A21b: icon-not-rendered fires when the family resolves and the WEIGHT picks a face
    without the glyph.

    A21's fixture varies the carrier, so the failing element has a visibly wrong font stack and a
    check that reads only `fontFamily` passes it. This fixture varies nothing but the weight: both
    spans carry the same class, request the same glyph and resolve the same declared webfont, so
    every family-based reading of the page says both are fine. One of them draws nothing.

    Measured on a clean-room pilot that shipped five blank icons under a clean LAYOUT: block, which
    is the failure this rule exists to make impossible. The `iw-solid` span is the negative
    control: reporting both means the rule went back to firing on the class.

    The finding must carry the weight. "Some font in this stack lacks the glyph" is not actionable
    on a stack of two; "at weight 400" names the one-line fix.
    """
    code, out, _, _ = render(FIXTURES / "icon-weight.zul")
    fails = []
    if code != 0:
        fails.append(f"icon-weight: expected exit 0, got {code}\n{out}")
    icons = [e for e in layout_entries(out) if e.startswith("icon-not-rendered")]
    if len(icons) != 1:
        fails.append(f"icon-weight: expected exactly one icon-not-rendered finding, got "
                     f"{len(icons)}:\n{icons}")
        return fails
    if "iw-blank" not in icons[0]:
        fails.append(f"icon-weight: the finding does not name the blank span: {icons[0]!r}")
    if "iw-solid" in icons[0]:
        fails.append(f"icon-weight: reported the span whose icon draws correctly -- the rule is "
                     f"firing on the class, not on what the font supplies: {icons[0]!r}")
    if "U+F53A" not in icons[0]:
        fails.append(f"icon-weight: the finding carries no codepoint measurement: {icons[0]!r}")
    if "400" not in icons[0]:
        fails.append(f"icon-weight: the finding does not name the weight, which is the whole "
                     f"difference between the two spans: {icons[0]!r}")
    return fails


def check_a22_a_missing_page_asset_is_reported():
    """A22: a missing asset reaches WARNINGS per URL, and the two causes stay separable.

    A docroot-relative <image> and a native <n:img> used to produce a blank box in the PNG and
    nothing at all in the text: the response filter kept only /zkau/web/ URLs, and the browser's
    own "Failed to load resource:" console line is dropped for the favicon's sake. Each now gets
    its own line naming the file to go and look at.

    The served pixel is the control that makes this test worth running, and it is only assertable
    from launcher 1.0.3 onwards: before it, nothing under the docroot was served at all, so
    "a file that IS there stays quiet" could not be distinguished from "nothing is ever served".
    A rule that reports the served asset too has stopped measuring anything.

    The ~./ miss keeps its own wording because the remedy differs -- a jar on the classpath, not
    an edit to the page -- and conflating the two would cost that signal.
    """
    code, out, _, _ = render(FIXTURES / "missing-asset.zul")
    fails = []
    if code != 0:
        fails.append(f"missing-asset: expected exit 0, got {code}\n{out}")
    warns = real_warnings(out)
    found = [w for w in warns if "page asset not found" in w]
    for expected in ("/img/does-not-exist.png", "/assets/nope.svg"):
        if not any(expected in w for w in found):
            fails.append(f"missing-asset: {expected} 404'd and was not reported -- a blank box "
                         f"in the image with silence in the text:\n{warns}")
    if any("present-pixel.png" in w for w in warns):
        fails.append(f"missing-asset: reported an asset the server actually served, so the rule "
                     f"is firing on every asset rather than on missing ones:\n{warns}")
    if not any("ZK resource not served" in w and "/zkau/web/" in w for w in warns):
        fails.append(f"missing-asset: the ~./ classpath miss lost its own wording, so the cause "
                     f"whose remedy is a dependency is no longer separable:\n{warns}")
    return fails


def check_a23_an_unidentified_launcher_is_not_given_a_version():
    """A23: the LAUNCHER: line names a version only when the digest proves it.

    A jar's identity is its bytes. The launcher manifest carries no version and the cache
    stores it under a plain name, so a jar whose digest is not the pinned one is a build this
    script cannot name -- and it used to name it anyway, printing the requested version. A run
    against a locally built 1.0.3 announced itself as `LAUNCHER: 1.0.2`.

    That became load-bearing when WARNINGS started reading a missing docroot asset as a real
    defect, which is only true from launcher 1.0.3 onwards. Someone judging those lines needs
    to know what ran, and this line is where they look.

    The test jar is the pinned one with a zip comment appended: different bytes, same entries,
    still runnable. That keeps the check independent of any second jar happening to be on the
    machine.
    """
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        altered = Path(tmp) / "zk-preview-launcher.jar"
        altered.write_bytes(Path(JAR).read_bytes())
        with zipfile.ZipFile(altered, "a") as z:
            z.comment = b"contract-test: same entries, different bytes"

        code, out, _, blob = render(GOLDEN, jar=str(altered))
        if code != 0:
            fails.append(f"altered jar: expected exit 0 -- an unpinned jar must still render, "
                         f"since building one locally is the point of the flag; got {code}\n{out}")
        if blob is None:
            fails.append("altered jar: no PNG, so the override stopped being usable")
        launcher = value(out, "LAUNCHER") or ""
        if launcher.startswith(LAUNCHER_VERSION):
            fails.append(f"LAUNCHER: claims the pinned version {LAUNCHER_VERSION} for a jar whose "
                         f"digest does not match it: {launcher!r}")
        if "sha256:" not in launcher:
            fails.append(f"LAUNCHER: does not say what it actually has -- the digest is the only "
                         f"identity an unpinned jar has: {launcher!r}")
        if str(altered) not in launcher or "named by" not in launcher:
            fails.append(f"LAUNCHER: does not say the jar was named explicitly, and which: "
                         f"{launcher!r}")
        # A jar the caller named is a choice, not a fault: it is stated once on the LAUNCHER:
        # line, and a WARNINGS entry for it was copied into reports by 20 of 20 writers.
        if "WARNINGS" in blocks(out):
            fails.append(f"an explicitly named jar raised a warning:\n{out}")

        # The environment variable names a jar just as explicitly, and gets the same treatment.
        code, out, _, _ = render(GOLDEN, explicit_jar=False,
                                 env={"ZUL_WRITER_LAUNCHER_JAR": str(altered)})
        launcher = value(out, "LAUNCHER") or ""
        if "named by" not in launcher or "WARNINGS" in blocks(out):
            fails.append(f"env jar: expected the LAUNCHER: note and no warning:\n{out}")

        # The control: the pinned jar itself must still be named, or the rule reports nothing.
        code, out, _, _ = render(GOLDEN)
        launcher = value(out, "LAUNCHER") or ""
        if LAUNCHER_VERSION not in launcher:
            fails.append(f"LAUNCHER: stopped naming the pinned build even when the digest "
                         f"matches: {launcher!r}")
    return fails


def check_a24_a_model_beside_literal_rows_is_reported():
    """A24: literal-rows-discarded names the two components with a model, and only those.

    Setting a model discards the rows written in the markup -- measured across four
    configurations, every time silently and with STATUS: ok. The page therefore renders
    correctly while its source keeps rows that display nothing, so no amount of looking at
    the image can find this; only the markup read against the render can.

    The fixture carries its own four negative controls, which is the point of this check.
    Paging, a collapsed tree node and an unselected tabpanel each legitimately keep a literal
    row off the page, and a rule that reports any of them has started reporting correct pages.
    """
    code, out, _, _ = render(FIXTURES / "literal-rows-discarded.zul")
    fails = []
    if code != 0:
        fails.append(f"literal-rows-discarded: expected exit 0, got {code}\n{out}")
    found = [e for e in layout_entries(out) if e.startswith("literal-rows-discarded")]
    for component in ("listbox#discardedList", "grid#discardedGrid"):
        if not any(component in e for e in found):
            fails.append(f"literal-rows-discarded: {component} has a model beside literal rows "
                         f"and was not reported:\n{found}")
    # Each control names the guard it exists to hold. A failure here is a false positive on a
    # page that is correct, which is worse than the miss the rule was written to prevent.
    for control, guard in (("pagedList", "paging renders only the first pageSize rows"),
                           ("collapsedTree", "a collapsed node hides its children"),
                           ("hiddenList", "an unselected tabpanel is absent from the DOM"),
                           ("staticList", "a plain static listbox has no model at all")):
        if any(control in e for e in found):
            fails.append(f"literal-rows-discarded: reported {control}, where {guard} -- "
                         f"the rule is firing on a correct page")
    if len(found) != 2:
        fails.append(f"literal-rows-discarded: expected exactly 2 findings, got {len(found)}:\n"
                     f"{found}")
    return fails


def check_a25_setmodel_is_seen_only_when_the_controller_runs():
    """A25: the MVC half, where setModel() is in a .java file no ZUL check can read.

    Two renders of one fixture, because the defect only exists in one of them: isolated, the
    composer never runs, the literal rows draw, and reporting them would be a lie. Under
    --run-controllers the model replaces them and the same markup is a real defect. A rule
    that fires in both modes is reading the markup and calling it a measurement.
    """
    fails = []
    fixture = FIXTURES / "literal-rows-setmodel.zul"

    code, out, _, _ = render(fixture)
    if code != 0:
        fails.append(f"literal-rows-setmodel (isolated): expected exit 0, got {code}\n{out}")
    if any(e.startswith("literal-rows-discarded") for e in layout_entries(out)):
        fails.append("literal-rows-setmodel: reported under CONTROLLERS: skipped, where the "
                     "composer never ran and the literal rows are on the page")

    code, out, _, _ = render(fixture, "--run-controllers")
    if code != 0:
        fails.append(f"literal-rows-setmodel (--run-controllers): expected exit 0, got {code}\n{out}")
    if value(out, "CONTROLLERS") != "executed":
        fails.append("literal-rows-setmodel: the composer did not run, so this check proved "
                     "nothing -- is the showcase compiled?")
    else:
        found = [e for e in layout_entries(out) if e.startswith("literal-rows-discarded")]
        if len(found) != 1:
            fails.append(f"literal-rows-setmodel: expected one finding under --run-controllers, "
                         f"got {len(found)}:\n{found}")
        elif "listbox#modelList" not in found[0]:
            fails.append(f"literal-rows-setmodel: the finding does not name the wired "
                         f"listbox: {found[0]!r}")
    return fails


def state_entries(stdout):
    """The STATE items, as raw `state | locator` strings. One pipe, where a LAYOUT finding
    has two -- which is why layout_entries() cannot pick these up by accident. Read only under
    the STATE: header, because a HIDDEN: line (`div#x | visible="false"`) has one pipe too."""
    entries, inside = [], False
    for line in stdout.splitlines():
        if not line.startswith("  "):
            inside = line.startswith("STATE:")
        elif inside and line.startswith("  - ") and line.count("|") == 1:
            entries.append(line.strip()[2:])
    return entries


def check_a26_collapsible_state_is_enumerated():
    """A26: every collapsible component is listed with the state it actually shipped in.

    This block claims nothing about right and wrong -- whether a closed groupbox is correct
    lives in the mockup, not in the page -- so what it has to get right is the reading itself.
    The fixture's ids say what each one should report, and the four components state
    themselves four different ways in the DOM (`z-groupbox-collapsed` when CLOSED,
    `z-nav-open` and `z-detail-open` when OPEN, and the tree's marker on its icon rather than
    on the item), so a reading that drifts to the DOM would invert at least one of them.

    The two negative controls are leaves. A treeitem with no children cannot collapse, and
    listing it would pad the one block whose whole value is being short enough to compare
    against a design by eye.
    """
    code, out, _, _ = render(FIXTURES / "collapsible-state.zul")
    fails = []
    if code != 0:
        fails.append(f"collapsible-state: expected exit 0, got {code}\n{out}")
    found = state_entries(out)
    expected = {"groupbox#gbOpen": "open", "groupbox#gbClosed": "closed",
                "nav#navOpen": "open", "nav#navClosed": "closed",
                "detail#detOpen": "open", "detail#detClosed": "closed",
                "treeitem#tiOpen": "open", "treeitem#tiClosed": "closed"}
    for locator, state in expected.items():
        hit = [e for e in found if e.endswith(locator)]
        if not hit:
            fails.append(f"collapsible-state: {locator} was not enumerated:\n{found}")
        elif not hit[0].startswith(state):
            fails.append(f"collapsible-state: {locator} reported as {hit[0]!r}, "
                         f"but the fixture ships it {state}")
    # A leaf has no children to hide, so its `open` is an implementation detail, not a state
    # anyone can compare with a design.
    if any("tiLeaf" in e for e in found):
        fails.append(f"collapsible-state: reported treeitem#tiLeaf, which has no children "
                     f"and cannot collapse:\n{found}")
    if len(found) != len(expected):
        fails.append(f"collapsible-state: expected exactly {len(expected)} items, "
                     f"got {len(found)}:\n{found}")
    header = value(out, "STATE")
    if not (header or "").startswith(f"{len(expected)} collapsible (4 open, 4 closed)"):
        fails.append(f"collapsible-state: the header must count what the list shows, got {header!r}")
    return fails


def check_a26c_state_lists_components_with_no_dom():
    """A26c: a collapsible component inside an invisible div or an unselected tabpanel is
    listed too. On EE, client render on demand ships those containers as empty placeholders,
    so the groupboxes inside them have no DOM element and a DOM scan dropped them -- the same
    page then listed different components on CE and EE. Read from the widget tree, both
    editions list all of them."""
    code, out, _, _ = render(FIXTURES / "hidden-collapsible-state.zul")
    fails = []
    if code != 0:
        fails.append(f"hidden-collapsible-state: expected exit 0, got {code}\n{out}")
    found = state_entries(out)
    expected = {"groupbox#gbShown": "open", "groupbox#gbHidden": "closed",
                "groupbox#gbInHidden": "open", "groupbox#gbInTab2": "closed",
                "nav#navHidden": "open"}
    for locator, state in expected.items():
        hit = [e for e in found if e.endswith(locator)]
        if not hit:
            fails.append(f"hidden-collapsible-state: {locator} was not enumerated:\n{found}")
        elif not hit[0].startswith(state):
            fails.append(f"hidden-collapsible-state: {locator} reported as {hit[0]!r}, "
                         f"expected {state}")
    if len(found) != len(expected):
        fails.append(f"hidden-collapsible-state: expected exactly {len(expected)} items, "
                     f"got {len(found)}:\n{found}")
    return fails


def check_a26b_a_page_without_one_has_no_state_block():
    """A26b: the block is omitted entirely when there is nothing collapsible, so every page
    that had no such component prints exactly what it printed before this existed. A block
    that appears saying `0 collapsible` would be a new line on every page in exchange for no
    information."""
    code, out, _, _ = render(GOLDEN)
    fails = []
    if code != 0:
        fails.append(f"golden page: expected exit 0, got {code}\n{out}")
    if "STATE" in blocks(out):
        fails.append(f"the golden page has nothing collapsible but printed a STATE block:\n{out}")
    return fails


def check_a27_hidden_at_first_paint_is_listed():
    """A27: a region the first paint does not show is listed, so an agent judging the image
    knows what it is not looking at. Outermost only (a hidden pane's children are hidden with
    it), the .zul's own `visible` expression quoted when the component has an id, and a
    <style> -- invisible by design -- never listed."""
    code, out, _, _ = render(FIXTURES / "hidden-at-first-paint.zul")
    fails = []
    if code != 0:
        fails.append(f"hidden-at-first-paint: expected exit 0, got {code}\n{out}")
    if not (value(out, "HIDDEN") or "").startswith("2 component(s) hidden at first paint"):
        fails.append(f"hidden-at-first-paint: expected a HIDDEN header counting 2:\n{out}")
    for expected in ('- div#detailPane | visible="false"', '- label "No results"'):
        if expected not in out:
            fails.append(f"hidden-at-first-paint: missing {expected!r}:\n{out}")
    for unexpected in ("detailTitle", "alwaysShown", "- style"):
        if unexpected in out.split("HIDDEN:", 1)[-1]:
            fails.append(f"hidden-at-first-paint: listed {unexpected!r}, which must not be:\n{out}")
    return fails


def check_a36_next_asks_for_the_unreached_state():
    """A36: after a render whose controllers ran, a list still empty (or a region still hidden)
    is a state the image never reached, so a NEXT: line asks for it -- after EMPTY:, before
    WARNINGS:. An isolated render of the same page has no controller to preselect from and
    prints no NEXT:, and neither does a controller render with nothing empty or hidden."""
    fixture = FIXTURES / "empty-after-controllers.zul"
    fails = []
    code, out, _, _ = render(fixture, "--run-controllers")
    if code != 0 or value(out, "CONTROLLERS") != "executed":
        return [f"empty-after-controllers --run-controllers: expected exit 0 and executed:\n{out}"]
    nxt = value(out, "NEXT")
    if not nxt or "listbox#payments is empty" not in nxt or "Rendering the other states" not in nxt:
        fails.append(f"empty-after-controllers: expected a NEXT line naming the empty list:\n{out}")
    printed = blocks(out)
    if "NEXT" in printed and "EMPTY" in printed:
        if printed.index("NEXT") < printed.index("EMPTY"):
            fails.append(f"empty-after-controllers: NEXT printed before EMPTY: {printed}")
        if "WARNINGS" in printed and printed.index("NEXT") > printed.index("WARNINGS"):
            fails.append(f"empty-after-controllers: NEXT printed after WARNINGS: {printed}")
    code, out, _, _ = render(fixture)
    if "NEXT" in blocks(out):
        fails.append(f"empty-after-controllers isolated: printed a NEXT line:\n{out}")
    code, out, _, _ = render(FIXTURES / "header-composer.zul", "--run-controllers")
    if "NEXT" in blocks(out):
        fails.append(f"header-composer --run-controllers: nothing empty or hidden, yet NEXT:\n{out}")
    return fails


def check_a36b_next_names_a_few_distinct_actionable_targets():
    """A36b: the NEXT: hint names at most NEXT_TARGET_CAP targets, one per kind, and says how
    many components it left out.

    It used to repeat one generic sentence whatever was hidden, so it pointed at a placeholder
    label, at 34 rows of a collapsed tree and at a button a server action reveals -- and was
    read as noise. Fed a state shaped like those cases, it has to name only what a render can
    reach: a tab's panel, a region the .zul gates on data, a list that is empty. Rows and
    anything inside them, a literal visible="false", and a second component of a kind already
    named are counted, not listed."""
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.findings import NEXT_TARGET_CAP, emit_next_state
    import contextlib
    import io

    def hidden(tag, ident="", **extra):
        return {"tag": tag, "id": ident, "text": "", "locator": f"${ident}" if ident else "",
                "reveal": None, "repeated": False, **extra}

    tab = {"locator": "$t2", "label": "Details"}
    hidden_items = ([hidden("treechildren", repeated=True) for _ in range(34)]
                    + [hidden("label", "none"), hidden("button", "approve"),
                       hidden("tabpanel", reveal=tab), hidden("tabpanel", reveal=tab),
                       hidden("div", "detail")])
    empty_items = [{"tag": "listbox", "id": "orders", "message": "", "repeated": False},
                   {"tag": "grid", "id": "", "message": "", "repeated": True}]
    state = {"hidden": {"total": len(hidden_items), "items": hidden_items},
             "empty": {"total": len(empty_items), "items": empty_items}}
    with tempfile.TemporaryDirectory() as tmp:
        zul = Path(tmp) / "p.zul"
        zul.write_text('<zk><label id="none" visible="false"/><button id="approve" visible="false"/>'
                       '<div id="detail" visible="@load(not empty vm.picked)"/></zk>')
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            emit_next_state(state, "executed", zul)
            emit_next_state(state, "skipped (isolated)", zul)
    lines = [l for l in shown.getvalue().splitlines() if l.startswith("NEXT: ")]
    fails = []
    if len(lines) != 1:
        return [f"expected exactly one NEXT line (none when isolated), got:\n{shown.getvalue()}"]
    line = lines[0]
    named = line.split("Not shown yet: ", 1)[1].split(". ", 1)[0].split("; ")
    if len(named) != NEXT_TARGET_CAP or not named[0].startswith("--click '$t2'"):
        fails.append(f"expected {NEXT_TARGET_CAP} targets starting with the tab click: {named}")
    for unwanted in ("label", "none", "approve", "treechildren", "grid"):
        if any(unwanted in n for n in named):
            fails.append(f"NEXT named {unwanted!r}, which a render cannot reach: {named}")
    if sum("--click" in n for n in named) != 1:
        fails.append(f"two tabpanels are one kind and are named once: {named}")
    if "more hidden or empty component(s) are not named" not in line:
        fails.append(f"NEXT does not say how many it left out: {line}")
    if "--replace <project file>=<edited copy> --run-controllers" not in line or "put it back" in line:
        fails.append(f"a non-live NEXT must render a --replace variant, never edit the project (D45): {line}")
    return fails


# --- The binding check (BINDINGS:) -------------------------------------------
# ?bindings=json ships with launcher 2.1.0, the pinned release.


def bindings_lines(stdout):
    """The `  ! ...` lines under the BINDINGS: header."""
    lines, inside = [], False
    for line in stdout.splitlines():
        if line.startswith("BINDINGS: "):
            inside = True
            continue
        if inside and not line.startswith("  "):
            break
        if inside and line.startswith("  ! "):
            lines.append(line[4:])
    return lines


def check_a37_bindings_reports_each_problem():
    """A37: the launcher's whole-page binding check is printed on every render, before LAYOUT:,
    one `!` line per problem with its line and a template mark, and carried in the JSON report.
    A binding problem is something to fix, not a render failure: exit 0."""
    import json
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "r.json"
        code, out, _, _ = render(FIXTURES / "bindings-broken.zul", "--report", f"json:{report}",
                                 jar=JAR)
        data = json.loads(report.read_text()) if report.is_file() else {}
    head = value(out, "BINDINGS") or ""
    if code != 0 or not head.startswith("3 problems"):
        return [f"bindings-broken: expected exit 0 and 'BINDINGS: 3 problems ...' (is "
                f"the launcher 2.1.0 or later?), got {code}:\n{out}"]
    lines = bindings_lines(out)
    wanted = [("line 13 ", "<button> onClick=@command", "[in template]"),
              ("line 16 ", "<label> value=@load", "named argument"),
              ("line 18 ", "<textbox> value=@command", "non-event attribute")]
    for prefix, where, text in wanted:
        if not any(l.startswith(prefix) and where in l and text in l for l in lines):
            fails.append(f"bindings-broken: no line starting {prefix!r} with {where!r} and "
                         f"{text!r}; lines: {lines}")
    if not all(" — fix: " in l for l in lines):
        fails.append(f"bindings-broken: every problem line must end with its fix: {lines}")
    if sum("[in template]" in l for l in lines) != 1:
        fails.append(f"bindings-broken: exactly one problem is inside the template: {lines}")
    printed = blocks(out)
    if "LAYOUT" in printed and printed.index("BINDINGS") > printed.index("LAYOUT"):
        fails.append(f"bindings-broken: BINDINGS printed after LAYOUT: {printed}")
    kinds = [p.get("kind") for p in ((data.get("bindings") or {}).get("problems") or [])]
    if kinds != ["expressionSyntax", "missingValue", "misplacedAnnotation"]:
        fails.append(f"bindings-broken: report.bindings.problems kinds are {kinds}")
    # Writers filter the output (`| grep -e LAYOUT -e WARN`); WARNINGS: has to carry it too.
    if "  - 3 binding problems — fix them first; see BINDINGS:" not in out:
        fails.append(f"bindings-broken: WARNINGS has no '3 binding problems' line:\n{out}")
    if "3 binding problems — fix them first; see BINDINGS:" not in (data.get("warnings") or []):
        fails.append(f"bindings-broken: report.warnings lacks the binding line: {data.get('warnings')}")
    return fails


def check_a37b_bindings_quiet_when_nothing_is_wrong():
    """A37b: a correct MVVM page reports 0 problems; an MVC page has nothing to check, and
    says so rather than printing a count that reads as a clean bill."""
    fails = []
    code, out, _, _ = render(FIXTURES / "listeners-mvvm.zul", jar=JAR)
    if not (value(out, "BINDINGS") or "").startswith("0 problems") or bindings_lines(out):
        fails.append(f"listeners-mvvm: expected 'BINDINGS: 0 problems', got:\n{out}")
    if "binding problem" in out:
        fails.append(f"listeners-mvvm: a clean page got a binding warning:\n{out}")
    code, out, _, _ = render(FIXTURES / "listeners-mvc.zul", jar=JAR)
    if "nothing to check" not in (value(out, "BINDINGS") or ""):
        fails.append(f"listeners-mvc: expected 'BINDINGS: ... nothing to check', got:\n{out}")
    return fails


def check_a37c_bindings_skipped_on_an_older_launcher():
    """A37c: a launcher without the endpoint answers the query with the page itself. The block
    says it was skipped and why, and the render is otherwise unaffected."""
    cache = Path(os.environ.get("ZUL_WRITER_CACHE_DIR") or Path.home() / ".cache/zul-writer")
    old = cache.expanduser() / "launcher/2.0.0/zk-preview-launcher.jar"
    if not old.is_file():
        # The skill downloads it, verified against the release's .sha256, into that cache.
        code, out, err, _ = render(GOLDEN, "--launcher-version", "2.0.0", explicit_jar=False,
                                   env={"ZUL_WRITER_LAUNCHER_JAR": ""})
        if not old.is_file():
            return [f"could not fetch launcher 2.0.0 into {old} (exit {code}):\n{out}{err}"]
    code, out, _, _ = render(FIXTURES / "bindings-broken.zul", jar=str(old))
    head = value(out, "BINDINGS") or ""
    if code != 0 or not head.startswith("skipped") or "cannot check bindings" not in head:
        return [f"launcher 2.0.0: expected exit 0 and 'BINDINGS: skipped — ... cannot check "
                f"bindings', got {code} / {head!r}"]
    return []


def check_a38_taught_binding_forms_parse_and_compute():
    """A38: every binding form SKILL.md Step 2 teaches parses (BINDINGS: 0 problems), runs with
    the ViewModel (CONTROLLERS: executed, no loadExpr failure) and computes the right value."""
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "out.png"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--run-controllers",
                           "--dump-dom", str(FIXTURES / "bindings-syntax-ok.zul"))
        dom_path = Path(value(out, "DOM") or tmp)  # no DOM: line leaves a directory, not a file
        dom = dom_path.read_text() if dom_path.is_file() else ""
    if code != 0 or value(out, "CONTROLLERS") != "executed":
        fails.append(f"bindings-syntax-ok: expected exit 0 and 'CONTROLLERS: executed', got {code}:\n{out}")
    if not (value(out, "BINDINGS") or "").startswith("0 problems"):
        fails.append(f"bindings-syntax-ok: expected 'BINDINGS: 0 problems', got:\n{out}")
    if not dom:
        fails.append(f"bindings-syntax-ok: no DOM dump written:\n{out}")
    for text in ("2 items", "2 rows", "word-ops-ok", "eq-ok", "first: a"):
        if dom and f">{text}<" not in dom:
            fails.append(f"bindings-syntax-ok: the page does not show {text!r}")
    return fails


def check_a37d_no_bindings_on_an_error_page():
    """A37d: an error page already names what is wrong; no BINDINGS: block is added to it."""
    code, out, _, _ = render(FIXTURES / "render-error.zul", jar=JAR)
    if "BINDINGS" in blocks(out):
        return [f"render-error: printed a BINDINGS block on the error page:\n{out}"]
    return []


def check_a31_rows_out_of_view_needs_a_short_cut_no_scrollbar_shows():
    """A31: a fixed-height list that cuts one row off a short list is reported, naming the
    component and how many rows show; a long list that is meant to scroll is not. Same height
    and width in both, so the only difference is how many rows fall outside it."""
    fails = []
    code, out, _, _ = render(FIXTURES / "layout-rows-out-of-view.zul")
    if code != 0:
        fails.append(f"layout-rows-out-of-view: expected exit 0, got {code}\n{out}")
    cut = [e for e in layout_entries(out) if e.startswith("rows-out-of-view")]
    if len(cut) != 1 or "listbox#shortCut" not in cut[0] or "2 of 3 rows in view; no scrollbar drawn" not in cut[0]:
        fails.append(f"layout-rows-out-of-view: expected one finding for listbox#shortCut reading "
                     f"'2 of 3 rows in view; no scrollbar drawn', got {cut}\n{out}")
    code, out, _, _ = render(FIXTURES / "layout-long-list-scrolls.zul")
    if code != 0:
        fails.append(f"layout-long-list-scrolls: expected exit 0, got {code}\n{out}")
    if any(e.startswith("rows-out-of-view") for e in layout_entries(out)):
        fails.append(f"layout-long-list-scrolls: a list that scrolls was reported:\n{out}")
    return fails


def check_a32_disabled_and_empty_are_listed_after_hidden():
    """A32: DISABLED names a button disabled at first paint and EMPTY a listbox with no rows
    and its emptyMessage, both in --report json too. An enabled button, a disabled one inside
    a hidden pane (HIDDEN's business) and a listbox with a row are not listed, and a page with
    none of them prints neither block."""
    import json
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(Path(tmp) / "out.png"),
                           "--report", f"json:{report}", str(FIXTURES / "disabled-and-empty.zul"))
        if code != 0:
            fails.append(f"disabled-and-empty: expected exit 0, got {code}\n{out}")
        if not (value(out, "DISABLED") or "").startswith("1 control(s) disabled at first paint"):
            fails.append(f"disabled-and-empty: expected a DISABLED header counting 1:\n{out}")
        if not (value(out, "EMPTY") or "").startswith("1 grid/listbox/tree with no rows at first paint"):
            fails.append(f"disabled-and-empty: expected an EMPTY header counting 1:\n{out}")
        for expected in ('- button#allocate | label="Allocate"',
                         '- listbox#payments | emptyMessage="No payments for this customer"'):
            if expected not in out:
                fails.append(f"disabled-and-empty: missing {expected!r}:\n{out}")
        for unexpected in ("Save", "Hidden action", "filled"):
            if unexpected in out.split("DISABLED:", 1)[-1]:
                fails.append(f"disabled-and-empty: listed {unexpected!r}, which must not be:\n{out}")
        printed = blocks(out)
        if "DISABLED" in printed and "EMPTY" in printed and "HIDDEN" in printed:
            if not printed.index("HIDDEN") < printed.index("DISABLED") < printed.index("EMPTY"):
                fails.append(f"disabled-and-empty: blocks out of order: {printed}")
        try:
            data = json.loads(report.read_text())
        except Exception as exc:
            return fails + [f"disabled-and-empty: the JSON report does not parse: {exc}"]
        if [i["locator"] for i in (data.get("disabled") or {}).get("items", [])] != ["button#allocate"]:
            fails.append(f"disabled-and-empty: report.disabled is {data.get('disabled')}")
        if [(i["id"], i["message"]) for i in (data.get("empty") or {}).get("items", [])] != \
                [("payments", "No payments for this customer")]:
            fails.append(f"disabled-and-empty: report.empty is {data.get('empty')}")
    code, out, _, _ = render(GOLDEN)
    for block in ("DISABLED", "EMPTY"):
        if block in blocks(out):
            fails.append(f"the golden page has no such state but printed a {block} block:\n{out}")
    return fails


def check_a33_browser_is_killed_not_closed():
    """A33: the browser is shut down by killing its process, not by browser.close().

    Measured 2026-12-17 (macOS, Chrome 159, Playwright 1.66): browser.close() took 10.3s on every
    page, three quarters of a render. The kill path falls back to close() silently on any error,
    so a render can be correct and slow again; the debug line is the only thing that tells them
    apart. Also asserted: the kill leaves no browser behind on Playwright's temporary profile.

    Other tools on the machine run Playwright too (2026-12-30: a theme indexer in another
    session failed this check twice). Every process of one browser carries its profile path;
    the main process is the one without --type=. A profile whose main process is alive under
    another pid is someone else's running browser and is left out. Ours lost its main process
    to the kill, so whatever of it remains is a helper that outlived the render.
    """
    fails = []
    code, _, err, blob = render(GOLDEN, "--debug")
    if code != 0 or not blob:
        fails.append(f"golden page: expected exit 0 and a PNG, got {code}")
    killed = re.search(r"browser: killed pid (\d+)", err)
    if not killed:
        skipped = [l for l in err.splitlines() if "browser kill skipped" in l]
        fails.append("the browser was closed the slow way, not killed: "
                     + (skipped[0] if skipped else "no kill line in --debug output"))
    if os.name != "nt":
        ps = subprocess.run(["ps", "-axww", "-o", "pid=,command="],
                            capture_output=True, text=True).stdout
        profiles = {}
        for line in ps.splitlines():
            profile = re.search(r"--user-data-dir=(\S*playwright_chromiumdev_profile\S*)", line)
            if profile:
                pid, command = line.split(None, 1)
                profiles.setdefault(profile.group(1), []).append((pid, command))
        killed_pid = killed.group(1) if killed else None
        left = [command for procs in profiles.values()
                if not any("--type=" not in c and p != killed_pid for p, c in procs)
                for _, command in procs]
        if left:
            fails.append(f"{len(left)} browser process(es) outlived the render: {left[0][:120]}")
    return fails


ZKXML_FIXTURES = REPO_ROOT / "test" / "preview-zkxml"
# Fixtures that need no Java and no project: a docroot of their own, named with --webapp.
OWN_FIXTURES = REPO_ROOT / "test" / "preview-fixtures"


def render_own(name, *extra):
    """A render of one fixture under test/preview-fixtures, with that folder as its docroot."""
    return render(OWN_FIXTURES / name, "--webapp", str(OWN_FIXTURES), *extra)


def check_a39_text_below_a_scrolling_body_is_not_clipped():
    """A39: text that lies past the edge of a scrolling ancestor is waiting to be scrolled to.

    A body with 12 rows and room for 3, itself inside a hard-clipping box, used to report every
    row below the visible area as clipped-text (79 findings on one real page, some with a
    negative box size) -- one working scroll reported as dozens of defects, which writers then
    learned to discount. The control is a label inside the same scroller, fully on view and cut
    by a 40px box of its own: that is real clipping and must still be reported.
    """
    code, out, _, _ = render_own("layout-scroll-containers.zul")
    fails = []
    if code != 0:
        fails.append(f"layout-scroll-containers: expected exit 0, got {code}\n{out}")
    clipped = [e for e in layout_entries(out) if e.startswith("clipped-text")]
    if not any("label#cutLabel" in e for e in clipped):
        fails.append(f"layout-scroll-containers: the label cut by its own box was not reported:\n{out}")
    rows = [e for e in clipped if "Row " in e]
    if rows:
        fails.append(f"layout-scroll-containers: rows waiting in a scroller were reported as "
                     f"clipped:\n{rows}")
    return fails


def check_a41_low_contrast_is_measured_per_colour_pair():
    """A41: text under the WCAG 2.x ratio is a LAYOUT finding, one line per colour pair.

    A design judge flagged faint values and white-on-amber badges on half the evaluation pages
    and the writer, reading its own PNG, never saw them. The fixture holds one passing pair
    and four controls: a white-on-amber badge and a faint readonly textbox (both reported,
    readonly is not exempt), a disabled button with the failing pair (WCAG exempts inactive
    components) and 24px text at 3.45:1 (large text needs only 3:1).
    """
    code, out, _, _ = render_own("layout-low-contrast.zul")
    expected = [
        'low-contrast | #ffffff on #f4c542 | 1.6:1 \u2014 1 element, e.g. label#warnBadge',
        'low-contrast | #b0b0b0 on #ffffff | 2.1:1 \u2014 1 element, e.g. textbox#faintValue',
    ]
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out)]
    if code != 0 or got != expected:
        return [f"layout-low-contrast: expected exit 0 and exactly {expected}, got {code}:\n{got}\n{out}"]
    return []


def check_a42_content_under_a_painted_positioned_box_is_covered():
    """A42: text a fixed (or sticky, or absolute) painted box lies over is a LAYOUT finding, and
    content that only SEEMS to lie under one is not.

    The fixture's bottom bar sits on top of two labels. The counter-fixture has the same bar with
    nothing under it, plus the near miss that matters in ZK: a scrolling body whose content box
    overlaps an absolutely positioned footer but is clipped by the scroller first, as a
    borderlayout centre is clipped by its south region.
    """
    fails = []
    code, out, _, _ = render_own("layout-covered-content.zul")
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out)]
    expected = [f"covered-content | label#{name} | under div#actionBar" for name in ("historyTitle", "historyNote")]
    if code != 0 or [e.split(" (")[0] for e in got] != expected:
        fails.append(f"layout-covered-content: expected exit 0 and exactly {expected}, got {code}:\n{got}")
    code, out, _, _ = render_own("layout-uncovered-content.zul")
    if code != 0 or any(e.startswith("covered-content") for e in layout_entries(out)):
        fails.append(f"layout-uncovered-content: nothing is covered, got {code}:\n{out}")
    return fails


def check_a43_titled_sections_below_the_first_screen_are_reported():
    """A43: a titled section the first screen does not show is an informational LAYOUT finding.

    Evaluation judges kept marking "key content not visible on the first screen" on pages whose
    PNG simply looked like it ended: a "Workflow history" heading at the bottom edge of a
    scrolling borderlayout centre, a panel below the viewport. The fixture holds all three shapes
    (heading cut by a scroll container, panel with a visible title and a sliver of body, groupbox
    wholly below the viewport). The counter-fixture holds sections that are in view, a long
    section whose first screen is plenty, and one under a collapsed parent. The rule is a prompt,
    so --fail-on-layout stays at 0, and --full-page, which shows the whole page, reports nothing.
    """
    fails = []
    size = ("--width", "1280", "--height", "600")
    code, out, _, _ = render_own("layout-below-fold.zul", *size)
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("below-fold")]
    expected = ['below-fold | heading "Workflow history" | 58 of 220 px visible (scroll container div#region)',
                'below-fold | panel "Reviewers" | 57 of 390 px visible (below the viewport)',
                'below-fold | groupbox "Audit trail" | 0 of 257 px visible, title not visible (below the viewport)']
    # Text metrics differ by a pixel or two between platforms (measured on Windows: 218 for 220,
    # 58 for 57), so the numbers match within 3 px and everything else exactly.
    def shape(entries):
        return [re.sub(r"\d+", "#", e) for e in entries]

    def near(a, b):
        return all(abs(int(x) - int(y)) <= 3
                   for x, y in zip(re.findall(r"\d+", a), re.findall(r"\d+", b)))
    if code != 0 or shape(got) != shape(expected) or not all(map(near, got, expected)):
        fails.append(f"layout-below-fold: expected exit 0 and {expected} (within 3 px), got {code}:\n{got}")
    code, out, _, _ = render_own("layout-below-fold.zul", *size, "--fail-on-layout")
    if code != 0:
        fails.append(f"layout-below-fold: an informational rule must not fail --fail-on-layout, got {code}")
    code, out, _, _ = render_own("layout-below-fold.zul", *size, "--full-page")
    if code != 0 or any(e.startswith("below-fold") for e in layout_entries(out)):
        fails.append(f"layout-below-fold: --full-page shows the whole page, nothing is below its fold:\n{out}")
    code, out, _, _ = render_own("layout-above-fold.zul", *size)
    if code != 0 or any(e.startswith("below-fold") for e in layout_entries(out)):
        fails.append(f"layout-above-fold: every titled section is in view, got {code}:\n{out}")
    return fails


SERVER_EVENTS = FIXTURES / "server-events.zul"
CLICKED_LABEL, TYPED_LABEL = "handled by the composer", "typed: a=b c"


def server_event_run(*flags):
    """Render server-events.zul with these flags, with the JSON report and the DOM dump read
    back: (exit code, stdout, report dict, DOM text, PNG bytes)."""
    return fixture_run(SERVER_EVENTS, *flags)


def fixture_run(zul, *flags):
    """Render one preview fixture with these flags: (exit code, stdout, report dict, DOM text,
    PNG bytes)."""
    with tempfile.TemporaryDirectory() as tmp:
        png, report_path = Path(tmp) / "o.png", Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--report", f"json:{report_path}",
                           "--dump-dom", *flags, str(zul))
        data = json.loads(report_path.read_text()) if report_path.is_file() else {}
        dom = png.with_suffix(".dom.html")
        return (code, out, data, dom.read_text() if dom.is_file() else "",
                png.read_bytes() if png.is_file() else b"")


def check_a44_clicks_and_typing_reach_the_controller_on_a_live_render():
    """A44: on a live render (the PAGE response carries X-ZK-Preview-AU: live) a click and a typed
    value run their @Listen handlers and the image shows the effect: `ok (server)`. Without the
    header -- a launcher older than 2.1.0 -- the same steps keep the honest `server event` row, so
    this check holds on both and says which one it saw. The steps run in command-line order and
    the text may contain '='."""
    code, out, data, dom, png = server_event_run(
        "--run-controllers", "--type", "$name=a=b c", "--click", "$go", "--click", "$nope")
    fails = []
    if code != 0:
        return [f"live steps: expected exit 0, got {code}\n{out}"]
    live = (data.get("controllers") or {}).get("liveAu")
    rows = [(c["action"], c["selector"], c["result"]) for c in data.get("clicks") or []]
    served = "ok (server)" if live else "server event"
    expected = [("type", "$name", served), ("click", "$go", served), ("click", "$nope", "no match")]
    if rows != expected:
        fails.append(f"steps (live AU: {live}): expected {expected}, got {rows}")
    if [c["text"] for c in data.get("clicks") or []][:1] != ["a=b c"]:
        fails.append(f"--type: the text was not split at the first '=': {data.get('clicks')}")
    if "type $name = a=b c" not in out:
        fails.append(f"CLICKS: has no row naming the typed text:\n{out}")
    shown = (CLICKED_LABEL in dom, TYPED_LABEL in dom)
    if shown != (bool(live), bool(live)):
        fails.append(f"after the steps the DOM should show the handlers' labels exactly when AU is "
                     f"live ({live}); saw clicked/typed: {shown}")
    return fails


def check_a44b_an_isolated_render_keeps_the_server_event_row():
    """A44b: without --run-controllers the zscript handlers still exist, but nothing answers the
    event: a click and typing stay `server event ... not shown` and the label keeps its first-paint
    text. (A composer's listeners do not exist there at all, so its button posts nothing.)"""
    code, out, data, dom, _ = server_event_run("--type", "$zname=x", "--click", "$zgo")
    fails = []
    if code != 0:
        return [f"isolated steps: expected exit 0, got {code}\n{out}"]
    if (data.get("controllers") or {}).get("liveAu"):
        fails.append("an isolated render reported liveAu")
    results = [c["result"] for c in data.get("clicks") or []]
    if results != ["server event", "server event"]:
        fails.append(f"isolated: expected two `server event` rows, got {results}")
    if "not shown" not in out:
        fails.append(f"isolated: the row does not say the effect is not shown:\n{out}")
    if "no script" not in dom:
        fails.append("isolated: the zscript handler's label changed, or the first-paint one is gone")
    return fails


def check_a44c_type_spec_splits_at_the_first_equals_outside_brackets():
    """A44c: `--type` takes `<selector>=<text>`; a '=' inside [...] or quotes belongs to the
    selector, any later one to the text, and a spec without a selector or '=' is a usage error."""
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.steps import PreviewStep, type_step
    cases = {"$name=a=b": ("$name", "a=b"),
             "input[name=q]=x": ("input[name=q]", "x"),
             "input[name='a=b']=": ("input[name='a=b']", ""),
             "$cb input=": ("$cb input", "")}
    fails = [f"type_step({spec!r}): expected {want}, got {tuple(type_step(spec)[1:3])}"
             for spec, want in cases.items() if tuple(type_step(spec)[1:3]) != want]
    code, _, err = cli("--launcher-jar", JAR, "--type", "no-equals-sign", str(GOLDEN))
    if code != 3 or "<css-selector>=<text>" not in err:
        fails.append(f"--type without '=': expected usage error 3 naming the syntax, got {code}: {err}")
    return fails


DROPDOWNS = FIXTURES / "dropdowns.zul"
DRAG_DROP = FIXTURES / "drag-drop.zul"


def check_a56_select_chooses_from_every_kind_of_dropdown():
    """A56: `--select '<locator>=<item label>'` chooses from a combobox, a selectbox, a
    `listbox mold="select"` and a bandbox, and each choice reaches the ViewModel's @command (on a
    live render the echo label shows it, and the row is `ok (server)`). An item the dropdown does
    not have is a `failed` row that names what it offers. The same choices with --click alone fail
    on the native selects, which is why the step exists."""
    code, out, data, dom, png = fixture_run(
        DROPDOWNS, "--run-controllers", "--select", "$assignee=Alice Wong", "--select", "$sel=Green",
        "--select", "$lst=Large", "--select", "$band=South", "--select", "$assignee=Carol")
    if code != 0:
        return [f"select steps: expected exit 0, got {code}\n{out}"]
    live = (data.get("controllers") or {}).get("liveAu")
    rows = [(c["action"], c["selector"], c["result"]) for c in data.get("clicks") or []]
    served = "ok (server)" if live else "server event"
    expected = [("select", "$assignee", served), ("select", "$sel", served),
                ("select", "$lst", served), ("select", "$band", served),
                ("select", "$assignee", "failed")]
    fails = []
    if rows != expected:
        fails.append(f"steps (live AU: {live}): expected {expected}, got {rows}")
    if "select $assignee = Alice Wong" not in out:
        fails.append(f"CLICKS: has no row naming the chosen item:\n{out}")
    if "it offers: Alice Wong, Bob Lee" not in out:
        fails.append(f"a missing item does not name what the dropdown offers:\n{out}")
    # The echo label only: every chosen label is also an item of its own dropdown, in the DOM
    # whether or not the choice reached the ViewModel.
    shown = [bool(re.search(r'<span[^>]*\bz-label\b[^>]*>' + re.escape(label) + '<', dom))
             for label in ("Alice Wong", "Green", "Large", "South")]
    if shown != [bool(live)] * 4:
        fails.append(f"after the steps the DOM should show the echoed choices exactly when AU is "
                     f"live ({live}); saw {shown}")
    if not png:
        fails.append("no PNG written")
    return fails


def check_a57_drag_drops_a_card_on_a_droppable_and_the_server_hears_it():
    """A57: `--drag '<source>=><target>'` presses on the source, moves and releases on the
    target, so ZK's draggable/droppable raises onDrop in the composer (live render: `ok (server)`,
    the card is in the second lane and the status label names it). A target that matches nothing
    is a `no match` row for that locator."""
    code, out, data, dom, png = fixture_run(
        DRAG_DROP, "--run-controllers", "--drag", "$card=>$done", "--drag", "$card=>$nowhere")
    if code != 0:
        return [f"drag steps: expected exit 0, got {code}\n{out}"]
    live = (data.get("controllers") or {}).get("liveAu")
    rows = [(c["action"], c["selector"], c["target"], c["result"]) for c in data.get("clicks") or []]
    served = "ok (server)" if live else "server event"
    expected = [("drag", "$card", "$done", served), ("drag", "$card", "$nowhere", "no match")]
    fails = []
    if rows != expected:
        fails.append(f"steps (live AU: {live}): expected {expected}, got {rows}")
    if "drag $card => $done" not in out:
        fails.append(f"CLICKS: has no row naming source and target:\n{out}")
    if ("Card A dropped in done" in dom) != bool(live):
        fails.append(f"the status label should name the drop exactly when AU is live ({live})")
    if not png:
        fails.append("no PNG written")
    return fails


def check_a58_select_and_drag_specs_split_outside_brackets():
    """A58: `--select` splits like `--type` (first '=' outside [...] and quotes); `--drag` splits
    at the first '=>' outside them, so `text=SD-1=>text=Done` and an attribute selector keep their
    own '='; a spec missing a side is a usage error naming the syntax."""
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.steps import drag_step, select_step
    select_cases = {"$cb=Alice Wong": ("$cb", "Alice Wong"),
                    "input[name=q]=a=b": ("input[name=q]", "a=b")}
    drag_cases = {"$card=>$done": ("$card", "$done"),
                  "text=SD-1=>text=In Progress": ("text=SD-1", "text=In Progress"),
                  "div[data-x='a=>b']=>$lane": ("div[data-x='a=>b']", "$lane"),
                  "$rows > row:nth-child(2)=>$lane": ("$rows > row:nth-child(2)", "$lane")}
    fails = [f"select_step({spec!r}): expected {want}, got {tuple(select_step(spec)[1:3])}"
             for spec, want in select_cases.items() if tuple(select_step(spec)[1:3]) != want]
    fails += [f"drag_step({spec!r}): expected {want}, got {(drag_step(spec).selector, drag_step(spec).target)}"
              for spec, want in drag_cases.items()
              if (drag_step(spec).selector, drag_step(spec).target) != want]
    for flag, spec, syntax in (("--select", "no-equals", "<css-selector>=<item label>"),
                               ("--drag", "$card", "<source selector>=><target selector>"),
                               ("--drag", "$card=>", "<source selector>=><target selector>")):
        code, _, err = cli("--launcher-jar", JAR, flag, spec, str(GOLDEN))
        if code != 3 or syntax not in err:
            fails.append(f"{flag} {spec!r}: expected usage error 3 naming the syntax, got {code}: {err}")
    return fails


POPUP_COVERS = FIXTURES / "popup-covers.zul"
POPUP_BESIDE = FIXTURES / "popup-beside.zul"


def check_a59_a_popup_over_the_next_control_is_reported_and_one_beside_it_is_not():
    """A59: a notification or a field error popup that lies on a control is a `popup-covers` LAYOUT
    finding, naming what it covers; the same popups opened into empty space are not reported.

    Live render only, because the notification is raised by the composer on Save. The fixture's
    notification opens to the right of Save, on Reset, and its error popup opens to the right of
    #qty, on the Unit Cost input; the counter-fixture opens the notification to the left of Save
    and leaves the Quantity column wide enough for the error popup.
    """
    steps = ("--run-controllers", "--click", "$save", "--type", "$qty=abc")
    fails = []
    code, out, data, _, _ = fixture_run(POPUP_COVERS, *steps)
    live = (data.get("controllers") or {}).get("liveAu")
    got = [e for e in layout_entries(out) if e.startswith("popup-covers")]
    expected = ['popup-covers | errorbox "digits only" | covers textbox in column "Unit Cost" of row 1']
    if live:
        expected.insert(0, 'popup-covers | notification "Your changes have been saved." | covers button#reset "Reset"')
    if code != 0 or [e.split(" (")[0] for e in got] != expected:
        fails.append(f"popup-covers: expected exit 0 and {expected} (live AU: {live}), got {code}: {got}")
    # `grep -A4 CLICKS` drops SUMMARY: and LAYOUT:, so the CLICKS: line repeats the counts.
    clicks_line = next((l for l in out.splitlines() if l.startswith("CLICKS:")), "")
    if not re.search(rf"measured after them: LAYOUT \d+ \(.*popup-covers {len(got)}\b", clicks_line):
        fails.append(f"CLICKS: line does not repeat the LAYOUT count: {clicks_line!r}")
    code, out, _, _, _ = fixture_run(POPUP_BESIDE, *steps)
    got = [e for e in layout_entries(out) if e.startswith("popup-covers")]
    if code != 0 or got:
        fails.append(f"popup-beside: nothing is under the popups, expected no popup-covers, got {code}: {got}")
    return fails


CLICK_BLOCKED = FIXTURES / "click-blocked.zul"
CLICK_CLEAR = FIXTURES / "click-clear.zul"


def check_a64_a_control_whose_centre_another_element_lies_on_is_reported_and_one_clear_of_it_is_not():
    """A64: a control whose centre another element lies on is a `click-blocked` LAYOUT finding naming
    that element, whether it paints (a later, positioned container over a toggle hanging below its
    card) or not (a transparent strip over a button); the same controls raised above the container
    or under a strip that lets clicks through are not reported.
    """
    fails = []
    code, out, _, _, _ = fixture_run(CLICK_BLOCKED)
    got = [e for e in layout_entries(out) if e.startswith("click-blocked")]
    expected = ["click-blocked | div#toggle | its centre is under div.cb-children, which takes the click",
                "click-blocked | button#apply | its centre is under div.cb-strip, which takes the click"]
    if code != 0 or got != expected:
        fails.append(f"click-blocked: expected exit 0 and {expected}, got {code}: {got}")
    code, out, _, _, _ = fixture_run(CLICK_CLEAR)
    got = [e for e in layout_entries(out) if e.startswith("click-blocked")]
    if code != 0 or got:
        fails.append(f"click-clear: nothing takes the clicks, expected no click-blocked, got {code}: {got}")
    return fails


FEEDBACK_FAR = FIXTURES / "feedback-far.zul"
FEEDBACK_NEAR = FIXTURES / "feedback-near.zul"


def check_a60_a_message_far_from_the_step_or_out_of_view_is_reported_and_one_beside_it_is_not():
    """A60: the text the last step made appear is a `feedback-far` LAYOUT finding when it is outside the
    viewport (a defect: exit 4 with --fail-on-layout) or more than 200 px from the control the step acted
    on (informational: exit 0). Not reported: an error beside its field, and a total that only changes.

    Live render only, because the composers answer the step. feedback-far.zul shows its confirmation
    500 px above Save: visible at the default viewport, scrolled off the top at a height of 400.
    feedback-near.zul types 0 into #quantity: the error appears beside the field, and the total 500 px
    above recalculates.
    """
    fails = []
    far = ("--run-controllers", "--click", "$save", "--fail-on-layout")
    code, out, data, _, _ = fixture_run(FEEDBACK_FAR, *far)
    live = (data.get("controllers") or {}).get("liveAu")
    got = [e for e in layout_entries(out) if e.startswith("feedback-far")]
    expected = ['feedback-far | label "Your changes were saved." | appeared 501 px above button#save "Save changes" (step 1: --click)']
    if code != 0 or got != (expected if live else []):
        fails.append(f"feedback-far (far, live AU: {live}): expected exit 0 and {expected}, got {code}: {got}")
    code, out, _, _, _ = fixture_run(FEEDBACK_FAR, *far, "--height", "400")
    got = [e for e in layout_entries(out) if e.startswith("feedback-far")]
    expected = ['feedback-far | label "Your changes were saved." | not visible: 139 px above the viewport, '
                'after acting on button#save "Save changes" (step 1: --click)']
    if code != (4 if live else 0) or got != (expected if live else []):
        fails.append(f"feedback-far (out of view, live AU: {live}): expected exit 4 and {expected}, got {code}: {got}")
    code, out, _, dom, _ = fixture_run(FEEDBACK_NEAR, "--run-controllers", "--type", "$quantity=0",
                                       "--fail-on-layout")
    got = [e for e in layout_entries(out) if e.startswith("feedback-far")]
    if code != 0 or got:
        fails.append(f"feedback-near: the error is beside the field and the total only changes, "
                     f"expected no feedback-far, got {code}: {got}")
    if live and "Total: 0.00" not in dom:
        fails.append("feedback-near: the step did not recalculate the total, so the check proves nothing")
    return fails


def own_fixture_run(name, *flags):
    """fixture_run for a fixture under test/preview-fixtures, which needs no Java: its folder is the docroot."""
    return fixture_run(OWN_FIXTURES / name, "--webapp", str(OWN_FIXTURES), *flags)


def check_a61_type_and_select_reach_the_control_a_label_names():
    """A61: `--select` and `--type` accept the label the user reads and act on the control it names:
    `text=Status=Resolved` chooses from the combobox after the label "Status" (a readonly combobox
    with no id), `text=Notes=...` types into the textbox in the grid row after "Notes", and a
    `$id` that lands on a label (the ZUL id of "Reporter") resolves the same way. The '=' of the
    `text=` prefix is not the separator, so the item or text follows the label's own name.
    A label that names a readonly combobox is no way to type: that step fails, it does not type
    into the next field."""
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.steps import select_step, type_step
    split_cases = [(select_step, "text=Status=Resolved", ("text=Status", "Resolved")),
                   (type_step, "text=Notes=a=b", ("text=Notes", "a=b")),
                   (type_step, "text=Notes=", ("text=Notes", "")),
                   (select_step, "input[name=q]=a=b", ("input[name=q]", "a=b"))]
    fails = [f"{step.__name__}({spec!r}): expected {want}, got {tuple(step(spec)[1:3])}"
             for step, spec, want in split_cases if tuple(step(spec)[1:3]) != want]
    code, out, data, _, _ = own_fixture_run(
        "label-controls.zul", "--select", "text=Status=Resolved", "--select", "text=Priority=Urgent",
        "--type", "text=Notes=Call back", "--type", "$reporterLabel=Ada", "--type", "text=Status=x")
    rows = [(c["action"], c["selector"], c["result"], c["readBack"]) for c in data.get("clicks") or []]
    expected = [("select", "text=Status", "ok", "Resolved"), ("select", "text=Priority", "ok", "Urgent"),
                ("type", "text=Notes", "ok", "Call back"), ("type", "$reporterLabel", "ok", "Ada"),
                ("type", "text=Status", "failed", None)]
    if code != 0 or rows != expected:
        fails.append(f"label-controls: expected exit 0 and {expected}, got {code}: {rows}\n{out}")
    return fails


def check_a62_a_missed_type_or_select_suggests_the_controls_of_that_kind_by_label():
    """A62: a --select or --type whose locator matches nothing says `try:` with the controls the step
    could act on, spelled by the label that names each (`text=Status`): selectable ones for --select
    (the two comboboxes), typable ones for --type (the three textboxes, not the readonly comboboxes). A --click
    keeps the old candidates, which are widgets rather than controls."""
    fails = []
    for flag, miss, want in (("--select", "$statusBox=Resolved", {"text=Status", "text=Priority"}),
                             ("--type", "$reporterBox=Ada", {"text=Subject", "text=Reporter", "text=Notes"})):
        _, out, data, _, _ = own_fixture_run("label-controls.zul", flag, miss)
        result = (data.get("clicks") or [{}])[0]
        if result.get("result") != "no match" or set(result.get("candidates") or []) != want:
            fails.append(f"{flag} {miss}: expected a no-match row with candidates {sorted(want)}, got {result}")
        if f"-- try: {', '.join(result.get('candidates') or ['?'])}" not in out:
            fails.append(f"{flag} {miss}: the CLICKS row does not end with the candidates:\n{out}")
    _, _, data, _, _ = own_fixture_run("label-controls.zul", "--click", "$statusBox")
    candidates = (data.get("clicks") or [{}])[0].get("candidates") or []
    if any(c.startswith("text=") for c in candidates):
        fails.append(f"--click: the candidates stay widgets, expected no text= locator, got {candidates}")
    return fails


CUT_BY_FOLD = ("--width", "1280", "--height", "400")


def check_a63_a_main_action_cut_by_the_fold_is_a_defect_and_one_wholly_on_screen_is_not():
    """A63: a filled button that is the page's main action and that the bottom edge cuts through is a
    `below-fold` finding -- `cut by the fold: N of M px visible` -- that is a defect (it would fail
    --fail-on-layout; the fixtures also hold other findings, so the check asks is_informational).
    Not reported: a filled button the fold cuts through while the main action is wholly on screen,
    and a main action on screen in full. A main action wholly below the fold stays informational (A54)."""
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.common import is_informational
    fails = []
    _, out, data, _, _ = own_fixture_run("layout-main-action-cut-by-fold.zul", *CUT_BY_FOLD)
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("below-fold")]
    pattern = r'below-fold \| button "Send reply" \| main action cut by the fold: \d+ of \d+ px visible'
    if len(got) != 1 or not re.fullmatch(pattern, got[0]):
        fails.append(f"layout-main-action-cut-by-fold: expected one line matching {pattern}, got:\n{got}")
    findings = [f for f in (data.get("layout") or {}).get("findings") or [] if f["rule"] == "below-fold"]
    if len(findings) != 1 or is_informational(findings[0]):
        fails.append(f"layout-main-action-cut-by-fold: the finding should be a defect, got {findings}")
    for name in ("layout-main-action-cut-secondary.zul", "layout-main-action-visible.zul"):
        _, out, _, _, _ = own_fixture_run(name, *CUT_BY_FOLD)
        if any(e.startswith("below-fold") for e in layout_entries(out)):
            fails.append(f"{name}: the main action is wholly on screen, expected no below-fold line, got:\n{out}")
    return fails


def locator_run(*flags):
    """Render click-locators.zul with these flags: (exit code, stdout, JSON clicks, DOM text)."""
    with tempfile.TemporaryDirectory() as tmp:
        png, report_path = Path(tmp) / "o.png", Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--report", f"json:{report_path}",
                           "--dump-dom", "--webapp", str(OWN_FIXTURES), *flags,
                           str(OWN_FIXTURES / "click-locators.zul"))
        data = json.loads(report_path.read_text()) if report_path.is_file() else {}
        dom = png.with_suffix(".dom.html")
        return code, out, data.get("clicks") or [], dom.read_text() if dom.is_file() else ""


def reached(dom):
    """The visible words of the element the step clicked: the run marks it data-preview-click."""
    found = re.search(r'<[a-z]+ [^>]*data-preview-click="[^"]*"[^>]*>([^<]*)', dom)
    return found.group(1) if found else None


def locator_reaches(locator, want, state=None):
    """Fails when `--click locator` does not click the element whose words are `want` (and, when
    given, leave `state` -- a class the clicked widget gains -- in the DOM)."""
    code, out, clicks, dom = locator_run("--click", locator)
    result = clicks[0]["result"] if clicks else None
    if code != 0 or result not in ("ok", "server event"):
        return [f"--click {locator!r}: expected a click, got exit {code}, {result}:\n{out}"]
    fails = []
    if reached(dom) != want:
        fails.append(f"--click {locator!r}: reached {reached(dom)!r}, expected {want!r}")
    if state and state not in dom:
        fails.append(f"--click {locator!r}: the DOM never shows {state}")
    return fails


def check_a45_a_zul_id_can_be_followed_by_a_combinator():
    """A45: `$id > child`, `$id + sibling` and `$id ~ sibling` are valid. The remainder after the
    `$id` used to be handed to querySelector on the widget's node, where a leading combinator is a
    SyntaxError: `$queueRows > row:nth-child(2) button` failed with "'> row...' is not a valid
    selector". `$id descendant` keeps meaning a descendant."""
    cases = {"$queueRows > tr:nth-child(2) button": "Take support",
             "$queueRows > .z-row:first-child + .z-row button": "Take support",
             "$queueRows > .z-row ~ .z-row:last-child button": "Take sales",
             "$queueGrid .z-row:first-child button": "Take billing"}
    return [fail for locator, want in cases.items() for fail in locator_reaches(locator, want)]


def check_a46_zul_style_locators_resolve_against_the_widget_tree():
    """A46: a writer names components and ZUL attributes -- `radio[label="Escalated"]`,
    `checkbox[label="..."]`, `$queueRows > row:nth-child(2) button` -- none of which exist in the
    DOM. CSS is tried first and, when it matches nothing, the same selector is read as ZK's own
    `@radio[label="Escalated"]` over the widget tree; the click lands on the clickable node (a
    checkbox's or radio's label), and `@` can be written outright. Plain CSS keeps its meaning."""
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.locate import to_zk_selector
    fails = []
    rewrites = {'radio[label="Escalated"]': '@radio[label="Escalated"]',
                'checkbox[label="a b > c"] button': '@checkbox[label="a b > c"] @button',
                '$rows > row:nth-child(2) button': '$rows > @row:nth-child(2) @button',
                'div.z-row:not(row) > .x': '@div.z-row:not(row) > .x'}
    fails += [f"to_zk_selector({css!r}): expected {want!r}, got {to_zk_selector(css)!r}"
              for css, want in rewrites.items() if to_zk_selector(css) != want]
    for locator, want, state in (
            ('radio[label="Escalated"]', "Escalated", "z-radio-on"),
            ('@radio[label="Escalated"]', "Escalated", "z-radio-on"),
            ('checkbox[label="Set up accounts and email"]', "Set up accounts and email", "z-checkbox-on"),
            ('$queueRows > row:nth-child(2) button', "Take support", None),
            ('$outcome radio[value="Resolved"]', "Resolved", "z-radio-on")):
        fails += locator_reaches(locator, want, state)
    code, out, clicks, dom = locator_run("--click", "button")   # plain CSS: Playwright's, unmarked
    if code != 0 or clicks[0]["result"] != "server event" or reached(dom) is not None:
        fails.append(f"--click 'button': plain CSS should still be answered by CSS alone:\n{out}")
    return fails


def check_a47_a_text_locator_clicks_the_control_that_reads_that():
    """A47: `text=Escalated` clicks the visible element whose own text or label matches: exact before
    contains, a button or link before a label. "Save and close" comes first in the DOM, yet
    `text=Save` takes the button that says exactly Save; `text=Take` (contains only) takes the
    first button; a radio and a checkbox are reached through their label."""
    fails = []
    for locator, want in (("text=Save", "Save"), ("text=Take", "Take billing"),
                          ("text=escalated", "Escalated"), ("text=Set up accounts", "Set up accounts and email")):
        fails += locator_reaches(locator, want)
    return fails


def check_a48_a_miss_names_locators_that_would_match():
    """A48: `no match` and `failed` end with `try: ...` -- up to 5 locators for widgets whose id,
    label or value is close to the word the selector used, or of the component type it named -- and
    the JSON `clicks[].candidates` carries the same list. A selector that matches nothing and
    resembles nothing gets no `try:`."""
    cases = {'$escalatedRadio': ["$radioEscalated", '@radio[label="Escalated"]'],
             'radio[label="Escalatd"]': ["$radioEscalated", '@radio[label="Escalated"]'],
             'text=Escalatd': ['@radio[label="Escalated"]'],
             '$queueRows > row:nth-child(9) button': ['@button[label="Take billing"]']}
    fails = []
    for locator, want in cases.items():
        code, out, clicks, _ = locator_run("--click", locator)
        row = clicks[0] if clicks else {}
        found = row.get("candidates") or []
        if code != 0 or row.get("result") != "no match":
            fails.append(f"--click {locator!r}: expected exit 0 and `no match`, got {code}, {row.get('result')}")
        if not set(want) <= set(found) or len(found) > 5:
            fails.append(f"--click {locator!r}: expected candidates {want} (at most 5), got {found}")
        if found and f"try: {', '.join(found)}" not in out:
            fails.append(f"--click {locator!r}: CLICKS: does not print the candidates:\n{out}")
    _, out, clicks, _ = locator_run("--click", "zzzzqqqq")
    if clicks[0]["candidates"] or "try:" in out:
        fails.append(f"--click 'zzzzqqqq': a miss that resembles nothing should suggest nothing: {clicks[0]}")
    return fails


def check_a49_rows_cut_by_a_scroll_container_with_no_cue_are_reported():
    """A49: a scroll container whose repeated rows run past its bottom edge, with no scrollbar to
    say so, is a LAYOUT finding naming how many rows show and how much of the next one.

    Judges kept writing "4 of 8 numbers visible, a sliver of the fifth, no scrollbar or count"
    about pictures the writer had read as complete. The fixture cuts a listbox and a plain div of
    repeated rows; a one-row cut of a short list stays rows-out-of-view's (reported once, not
    twice). The controls: a listbox with room for every row, a box of unrelated blocks (not rows)
    and the 12-row list in a 3-row box, where most of the list lies below the edge and plainly
    scrolls. The rule is a defect, so --fail-on-layout exits 4 on the fixture.
    """
    fails = []
    code, out, _, _ = render_own("layout-cut-rows.zul")
    cut = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("cut-rows")]
    patterns = [r"cut-rows \| listbox#numbers \| 4 of 8 rows visible, row 5 cut at \d+%",
                r"cut-rows \| div#feed \| 3 of 5 rows visible, row 4 cut at \d+%"]
    if code != 0 or len(cut) != 2 or not all(re.fullmatch(p, e) for p, e in zip(patterns, cut)):
        fails.append(f"layout-cut-rows: expected exit 0 and cut-rows lines matching {patterns}, got {code}:\n{cut}")
    if any(e.startswith("rows-out-of-view") for e in cut) or not any(
            e.startswith("rows-out-of-view | listbox#short") for e in layout_entries(out)):
        fails.append(f"layout-cut-rows: listbox#short is rows-out-of-view's, once:\n{out}")
    code, _, _, _ = render_own("layout-cut-rows.zul", "--fail-on-layout")
    if code != 4:
        fails.append(f"layout-cut-rows: cut-rows is a defect, --fail-on-layout expected exit 4, got {code}")
    code, out, _, _ = render(FIXTURES / "layout-long-list-scrolls.zul")
    if code != 0 or any(e.startswith("cut-rows") for e in layout_entries(out)):
        fails.append(f"layout-long-list-scrolls: a list that mostly lies below the edge scrolls plainly:\n{out}")
    return fails


def check_a50_a_click_area_under_24_px_is_reported():
    """A50: an interactive control with a click area under 24x24 px (WCAG 2.5.8) is a LAYOUT
    finding, and the controls that merely look small are not.

    Judges flagged tree arrows and expand/collapse buttons of 6-18px. The fixture reports an
    icon-only button, a checkbox with no label and a pointer-cursor div. It stays silent for a
    big icon button, a disabled one, a checkbox measured together with its label, a link made of
    text, and a 10px icon inside a clickable row that answers the same click.
    """
    code, out, _, _ = render_own("layout-small-target.zul")
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("small-target")]
    expected = ["small-target | button#closeIcon | 18x24 px click area (minimum 24x24)",
                "small-target | checkbox#bare | 20x20 px click area (minimum 24x24)",
                "small-target | div#chip | 14x14 px click area (minimum 24x24)"]
    if code != 0 or got != expected:
        return [f"layout-small-target: expected exit 0 and exactly {expected}, got {code}:\n{got}"]
    return []


def check_a51_same_looking_filled_buttons_in_one_group_are_an_informational_finding():
    """A51: two or more buttons of one group that wear the same coloured fill are reported, as a
    prompt that never fails --fail-on-layout.

    Judges flagged Back drawn exactly like Next and like an irreversible "Activate line". The
    fixture groups three default buttons; the controls are a group whose buttons differ (grey,
    outlined, filled), a row of icon-only buttons and a lone button.
    """
    fails = []
    code, out, _, _ = render_own("layout-flat-buttons.zul")
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("flat-buttons")]
    expected = ['flat-buttons | hlayout#wizardNav | 3 buttons look alike (background #0b5fa5, text #ffffff): '
                '"Back", "Next", "Activate line"']
    if code != 0 or got != expected:
        fails.append(f"layout-flat-buttons: expected exit 0 and exactly {expected}, got {code}:\n{got}")
    printed = out.splitlines()
    finding = next((i for i, l in enumerate(printed) if l.startswith("  - flat-buttons")), None)
    if finding is None or not printed[finding].endswith("  [prompt]"):
        fails.append(f"layout-flat-buttons: an informational finding must end with [prompt]:\n{out}")
    elif not printed[finding + 1].startswith("    fix: "):
        fails.append(f"layout-flat-buttons: the finding must be followed by a `    fix:` line:\n{out}")
    code, _, _, _ = render_own("layout-flat-buttons.zul", "--fail-on-layout")
    if code != 0:
        fails.append(f"layout-flat-buttons: an informational rule must not fail --fail-on-layout, got {code}")
    return fails


TYPE_READ_BACK = FIXTURES / "type-read-back.zul"


def check_a52_a_typed_value_the_page_threw_away_is_not_ok():
    """A52: after a `--type` step settles the field is read back. A page that empties it (a
    ViewModel setting the property to null) reads `value changed`, one whose error box rejects it
    reads `rejected: <message>`, and a value the page kept -- or only formatted (`1000` as
    `1,000.00`) -- stays `ok`. JSON carries the field's text as `clicks[].readBack`.

    The T11 journal-entry page typed 100 into a decimalbox, got `ok (server)`, and the field came
    back empty with the totals at 0: nothing on the page said the value had been lost.
    """
    sys.path.insert(0, str(SCRIPT.parent))
    from preview.steps import represents
    equal = {("100", "100.00"): True, ("1000", "1,000.00"): True, (" 5 ", "5"): True, ("abc", "abc"): True,
             ("100", ""): False, ("100", "10"): False, ("abc", "ABC"): False, ("1,5", "1.5"): False}
    fails = [f"represents{pair}: expected {want}" for pair, want in equal.items() if represents(*pair) != want]
    with tempfile.TemporaryDirectory() as tmp:
        png, report_path = Path(tmp) / "o.png", Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--report", f"json:{report_path}",
                           "--run-controllers", "--type", "$kept=100", "--type", "$formatted=1000",
                           "--type", "$dropped=100", "--type", "$limited=-5", str(TYPE_READ_BACK))
        data = json.loads(report_path.read_text()) if report_path.is_file() else {}
    if code != 0:
        return fails + [f"type-read-back: expected exit 0, got {code}\n{out}"]
    live = (data.get("controllers") or {}).get("liveAu")
    rows = {c["selector"]: c for c in data.get("clicks") or []}
    expected = {"$kept": ("ok", "100.00"),
                "$formatted": ("ok (server)" if live else "server event", "1,000.00"),
                "$dropped": ("value changed", "") if live else ("server event", "100.00"),
                "$limited": ("rejected", "-5")}
    for selector, want in expected.items():
        got = (rows.get(selector, {}).get("result"), rows.get(selector, {}).get("readBack"))
        if got != want:
            fails.append(f"type {selector} (live AU: {live}): expected (result, readBack) {want}, got {got}")
    if rows.get("$limited", {}).get("detail") != "amounts cannot be negative":
        fails.append(f"$limited: the rejection should carry the error box message: {rows.get('$limited')}")
    if live and "value changed | type $dropped = 100 | typed '100', the field reads '' after the round trip" \
            not in re.sub(r" +\|", " |", out):
        fails.append(f"CLICKS: has no row saying the field reads '' after the round trip:\n{out}")
    return fails


def check_a53_a_child_that_makes_a_cell_draw_an_ellipsis_is_reported():
    """A53: an inline-level child that crosses the content box of an `overflow:hidden;
    text-overflow:ellipsis` cell, so that Chrome paints "..." in the padding beside it, is a LAYOUT
    finding naming the child and the overshoot.

    Every input and Remove button of the T11 journal-entry grid wore a stray "..." (0.3-0.4px of
    hflex rounding), judges flagged it, and the audit had 0 findings. The fixture crosses by 0.4px
    (a textbox) and 6px (a button); the controls fit, are clamped by max-width:100%, sit in a block
    wrapper, or reach the padding edge where the glyph is hidden. A defect: --fail-on-layout exits 4.
    """
    fails = []
    code, out, _, _ = render_own("layout-cell-ellipsis.zul")
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("cell-ellipsis")]
    patterns = [r'cell-ellipsis \| textbox#tight \| crosses its cell\'s content box by 0\.4px, so Chrome draws "\u2026" beside it; .*max-width:100%.*',
                r'cell-ellipsis \| button#wide \| crosses its cell\'s content box by 6\.0px, so Chrome draws .*']
    if code != 0 or len(got) != 2 or not all(re.fullmatch(p, e) for p, e in zip(patterns, got)):
        fails.append(f"layout-cell-ellipsis: expected exit 0 and two cell-ellipsis lines matching {patterns}, got {code}:\n{got}")
    code, _, _, _ = render_own("layout-cell-ellipsis.zul", "--fail-on-layout")
    if code != 4:
        fails.append(f"layout-cell-ellipsis: a defect, --fail-on-layout expected exit 4, got {code}")
    return fails


def check_a54_a_main_action_below_the_first_screen_is_an_informational_finding():
    """A54: a filled coloured button that is the page's main action but lies below the first screen
    is a `below-fold` finding, a prompt that never fails --fail-on-layout.

    Both judges of the I11 ticket page wrote that "Send reply" was below the fold at 1366x768; the
    section rule only knew titled sections. The fixture has the page's only filled button under a
    1400px spacer, plus a disabled one and a button in a grid row (neither is the main action). The
    counter-fixture shows its main action on the first screen, so the filled "Live chat" far below
    it, which is a long page and not a hidden action, stays silent.
    """
    fails = []
    code, out, _, _ = render_own("layout-main-action-below-fold.zul")
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("below-fold")]
    pattern = r'below-fold \| button "Send reply" \| main action not visible on the first screen \(starts \d+ px below the viewport\)'
    if code != 0 or len(got) != 1 or not re.fullmatch(pattern, got[0]):
        fails.append(f"layout-main-action-below-fold: expected exit 0 and one line matching {pattern}, got {code}:\n{got}")
    code, _, _, _ = render_own("layout-main-action-below-fold.zul", "--fail-on-layout")
    if code != 0:
        fails.append(f"layout-main-action-below-fold: an informational rule must not fail --fail-on-layout, got {code}")
    code, out, _, _ = render_own("layout-main-action-visible.zul")
    if code != 0 or any(e.startswith("below-fold") for e in layout_entries(out)):
        fails.append(f"layout-main-action-visible: the main action is on the first screen, got {code}:\n{out}")
    return fails


def check_a55_a_box_left_mostly_empty_is_an_informational_finding():
    """A55: a framed box (border or distinct fill) with a large empty area under its content is an
    `empty-fill` finding naming the outermost such box, a prompt (it is in INFORMATIONAL_LAYOUT_RULES).

    Both judges of the I04 customer page wrote that the table panel is 170-250px taller than its 4-6
    rows (rounds 4 and 14), and the picture did not make the writer see it. The fixture has a tabbox
    with a fixed height around a 4-row grid (one line for the tabbox, panel and grid share the strip)
    and a 300px bordered card around one line. The counter-fixture has a tabbox that sizes to its rows,
    a listbox that scrolls 12 rows, a tall listbox showing its emptyMessage, and a card only a little
    taller than its text.
    """
    fails = []
    code, out, _, _ = render_own("layout-empty-fill.zul")
    got = [re.sub(r"\s+\|", " |", e) for e in layout_entries(out) if e.startswith("empty-fill")]
    patterns = [r"empty-fill \| tabbox#invoices \| content ends \d+ px above the bottom of a 420 px box; drop the height or vflex .*rows=\"N\"",
                r"empty-fill \| div#card \| content ends \d+ px above the bottom of a 300 px box; .*"]
    if code != 0 or len(got) != 2 or not all(re.fullmatch(p, e) for p, e in zip(patterns, got)):
        fails.append(f"layout-empty-fill: expected exit 0 and two lines matching {patterns}, got {code}:\n{got}")
    code, out, _, _ = render_own("layout-empty-fill-quiet.zul")
    if code != 0 or any(e.startswith("empty-fill") for e in layout_entries(out)):
        fails.append(f"layout-empty-fill-quiet: nothing here leaves a large empty area, got {code}:\n{out}")
    return fails


def check_a40_hidden_lines_carry_selectors_the_flags_accept():
    """A40: every HIDDEN: line ends in a selector --probe finds, and a tab's panel names the
    click that opens it.

    A bare `- tabpanel` or `- vlayout` cannot be fed to --click or --probe, so the one list of
    what the image does not show left the reader to guess a selector for each entry. The
    fixture has panels and a layout with no id, which is where a bare tag name was all there was.
    """
    code, out, _, _ = render_own("hidden-locators.zul")
    fails = []
    hidden = re.findall(r"^  - (.*)$", out.split("HIDDEN:", 1)[-1].split("\n\n")[0], re.M)
    if code != 0 or len(hidden) != 4:
        return [f"hidden-locators: expected exit 0 and 4 HIDDEN entries, got {code}:\n{out}"]
    selectors = [m.group(1) for line in hidden if (m := re.search(r" \| at '([^']+)'", line))]
    if len(selectors) != len(hidden):
        fails.append(f"hidden-locators: an entry has no `at '<selector>'`:\n{hidden}")
    reveals = [m.group(1) for line in hidden if (m := re.search(r"reveal: --click '([^']+)'", line))]
    if len(reveals) != 2:
        fails.append(f"hidden-locators: both unselected tabpanels should name their tab:\n{hidden}")
    probes = [arg for selector in selectors for arg in ("--probe", selector)]
    clicks = [arg for selector in reveals for arg in ("--click", selector)]
    code, out, _, _ = render_own("hidden-locators.zul", *probes)
    if "0 matches" in out or "no match" in out:
        fails.append(f"hidden-locators: a printed selector matched nothing:\n{out}")
    code, out, _, _ = render_own("hidden-locators.zul", *clicks)
    opened = re.findall(r"^  - ok \| ", out.split("CLICKS:", 1)[-1].split("\nBINDINGS")[0], re.M)
    if len(opened) != len(reveals):
        fails.append(f"hidden-locators: {len(reveals)} reveal clicks, {len(opened)} ran ok:\n{out}")
    return fails


def check_a34_project_zk_xml_is_named_and_its_failure_reported():
    """A34: the ZKXML: line names the docroot's WEB-INF/zk.xml and whether it applied.

    Launcher 2.0.0 applies the look-and-feel settings of the project's zk.xml (measured: a
    density setting changed a button's height, a theme-uri stylesheet was linked) and says so
    nowhere a caller could read: a file it cannot parse is reported on its stderr only, and the
    page still renders, just without the theme. Three docroots: one whose theme-uri must show up
    in the rendered DOM, one with no zk.xml, one that is not well-formed.
    """
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        root = ZKXML_FIXTURES / "applied"
        png = Path(tmp) / "applied.png"
        code, out, _ = cli("--launcher-jar", JAR, "--webapp", str(root), "--out", str(png),
                           "--dump-dom", "--report", "json", str(root / "page.zul"))
        line = value(out, "ZKXML") or ""
        if code != 0 or str(root / "WEB-INF" / "zk.xml") not in line or "applied" not in line:
            fails.append(f"applied: ZKXML does not name the file as applied: {line!r} (exit {code})")
        dom = png.with_suffix(".dom.html")
        if not dom.is_file() or "zkxml-probe.css" not in dom.read_text(encoding="utf-8"):
            fails.append("applied: the zk.xml theme-uri stylesheet is not in the rendered DOM, "
                         "so the line claims something the page does not show")
        report = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
        if report.get("zkXml", {}).get("applied") is not True:
            fails.append(f"applied: report.zkXml is {report.get('zkXml')}")
    code, out, _, _ = render(ZKXML_FIXTURES / "none" / "page.zul", "--webapp",
                             str(ZKXML_FIXTURES / "none"))
    if not (value(out, "ZKXML") or "").startswith("none"):
        fails.append(f"none: ZKXML is {value(out, 'ZKXML')!r}, expected 'none ...'")
    root = ZKXML_FIXTURES / "unreadable"
    code, out, _, _ = render(root / "page.zul", "--webapp", str(root))
    if "ignored" not in (value(out, "ZKXML") or ""):
        fails.append(f"unreadable: ZKXML is {value(out, 'ZKXML')!r}, expected it to say ignored")
    if not any("zk.xml could not be read" in w for w in real_warnings(out)):
        fails.append(f"unreadable: the launcher's notice did not reach WARNINGS:\n{out}")
    return fails


def check_a30_click_runs_client_side_and_names_server_events():
    """A30: --click opens what the first paint hides, client-side, and says so per selector:
    `ok` for a tab and a dropdown, `server event` for a button whose handler the preview never
    runs, `no match` -- with the $id spelling -- for a ZUL id written as a CSS id. Absent the
    flag there is no CLICKS block, and on the error page the clicks are skipped, not faked."""
    fixture = FIXTURES / "click-client-side.zul"
    popup = ".z-combobox-popup"
    fails = []
    _, plain_out, _, _ = render(fixture)
    if "CLICKS:" in plain_out:
        fails.append("a run without --click printed a CLICKS block; absence is the contract")
    with tempfile.TemporaryDirectory() as tmp:
        report_path = Path(tmp) / "r.json"
        code, out, _ = cli("--launcher-jar", JAR, "--out", str(Path(tmp) / "o.png"),
                           "--report", f"json:{report_path}", "--probe", popup,
                           "--click", "$t2", "--click", "$btn", "--click", "#t1",
                           "--click", ".nothing-here", "--click", "$cb .z-combobox-button",
                           str(fixture))
        data = json.loads(report_path.read_text()) if report_path.is_file() else {}
    if code != 0:
        fails.append(f"--click: expected exit 0, got {code}\n{out}")
    results = [(c["selector"], c["result"]) for c in data.get("clicks") or []]
    # The dropdown last: any later click lands outside it and closes it, as it would for a user.
    expected = [("$t2", "ok"), ("$btn", "server event"), ("#t1", "no match"),
                (".nothing-here", "no match"), ("$cb .z-combobox-button", "ok")]
    if results != expected:
        fails.append(f"--click results: expected {expected}, got {results}")
    if "written $t1" not in out:
        fails.append(f"--click '#t1': the no-match line does not offer the $t1 spelling:\n{out}")
    shown = [e["styles"]["display"] for p in data.get("probe") or [] for e in p["elements"]]
    if not shown or "none" in shown:
        fails.append(f"--click: the combobox popup is not displayed after the click: {shown}")
    if not (value(out, "HIDDEN") or "").startswith("1 component(s) hidden after the clicks"):
        fails.append(f"--click: expected HIDDEN to count Panel ONE alone, after the clicks:\n{out}")
    _, err_out, _, _ = render(FIXTURES / "render-error.zul", "--click", "$t2")
    if value(err_out, "CLICKS") != "skipped — the error page is not your UI":
        fails.append(f"--click on the error page: expected a skipped CLICKS line:\n{err_out}")
    return fails


def renderer_argv(stderr):
    """The launcher command line, as --debug lists it one item per line."""
    lines = stderr.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("debug: renderer argv ("):
            count = int(line.rsplit("(", 1)[1].rstrip(")"))
            return [l.removeprefix("debug:     ") for l in lines[i + 1:i + 1 + count]]
    return []


def check_a28_a_long_classpath_travels_in_a_file():
    """A28: past CLASSPATH_FILE_THRESHOLD the classpath goes to the launcher in a file.

    Windows rejects a command line over 32767 characters (zkoss/zkidea#75), so a large
    project could not start the renderer at all. From launcher 1.0.8 the script hands such a
    classpath over with --classpath-file. It must not do that for a jar it cannot name: an
    older launcher stops on an option it does not know, so an unidentified build keeps the
    inline form.

    The long classpath is the real one from a normal run, padded with empty directories --
    harmless to the class loader, and long enough to cross the threshold. They have to be
    distinct and exist, because the script drops duplicate and missing entries.
    """
    fails = []
    code, _, err, _ = render(GOLDEN, "--debug")
    argv = renderer_argv(err)
    if code != 0 or "--classpath" not in argv:
        return [f"control run: expected exit 0 and an inline --classpath; got {code}, {argv[:4]}"]
    if "--classpath-file" in argv:
        fails.append("a short classpath went to a file; it should stay inline")
    real = argv[argv.index("--classpath") + 1]

    with tempfile.TemporaryDirectory() as tmp:
        pads = [Path(tmp) / f"pad-{i:03d}" for i in range(9000 // len(tmp) + 1)]
        for pad in pads:
            pad.mkdir()
        padded = os.pathsep.join([real] + [str(pad) for pad in pads])
        code, out, err, blob = render(GOLDEN, "--debug", "--classpath", padded)
        argv = renderer_argv(err)
        if code != 0 or blob is None:
            fails.append(f"long classpath: expected exit 0 and a PNG; got {code}\n{out}")
        if "--classpath-file" not in argv or "--classpath" in argv:
            fails.append(f"long classpath was not handed over in a file: {argv[:4]}")
        else:
            left = Path(argv[argv.index("--classpath-file") + 1])
            if left.exists():
                fails.append(f"the classpath file outlived the start-up: {left}")

        altered = Path(tmp) / "zk-preview-launcher.jar"
        altered.write_bytes(Path(JAR).read_bytes())
        with zipfile.ZipFile(altered, "a") as z:
            z.comment = b"contract-test: same entries, different bytes"
        code, out, err, _ = render(GOLDEN, "--debug", "--classpath", padded, jar=str(altered))
        argv = renderer_argv(err)
        if code != 0 or "--classpath-file" in argv:
            fails.append(f"unidentified jar: expected the inline form and exit 0; got {code}, "
                         f"{argv[:4]}")
    return fails


def listener_lines(stdout, marker):
    """The LISTENERS block's entries of one kind: `!` problems, `?` undetermined, `-` rows."""
    lines, inside = [], False
    for line in stdout.splitlines():
        if line.startswith("LISTENERS: "):
            inside = True
            continue
        if inside and not line.startswith("  "):
            break
        if inside and line.startswith(f"  {marker} "):
            lines.append(line[4:])
    return lines


def check_a29_listeners_mvc():
    """A29: --listeners wires a @Listen to its handler and puts what can never run first.

    #ghost is a @Listen selector the page does not have and missingTarget a forward target
    that does not exist; both are the launcher's own warnings. #save is the control: wired,
    with the line found from its id, because ZK records no line for an MVC start tag."""
    code, out, _, _ = render(FIXTURES / "listeners-mvc.zul", "--listeners")
    fails = []
    if code != 0:
        return [f"listeners-mvc: expected exit 0 (a listener problem is not a render failure), "
                f"got {code}\n{out}"]
    problems, rows = listener_lines(out, "!"), listener_lines(out, "-")
    if not any("#ghost" in p and "never runs" in p for p in problems):
        fails.append(f"listeners-mvc: no problem names the @Listen(\"#ghost\") that matches "
                     f"nothing; problems: {problems}")
    if not any("missingTarget" in p for p in problems):
        fails.append(f"listeners-mvc: no problem names the missing forward target; "
                     f"problems: {problems}")
    if not any(r.startswith("button#save line 9 ") and "ListenersComposer#save" in r
               for r in rows):
        fails.append(f"listeners-mvc: #save is not listed as wired, with line 9; rows: {rows}")
    if not any("zscript (line 11)" in r for r in rows):
        fails.append(f"listeners-mvc: the zscript onClick is missing; rows: {rows}")
    return fails


def check_a29b_listeners_mvvm():
    """A29b: a @command with no ViewModel method is a problem, and placeholder rows collapse.

    'sav' is not a method of ListenersViewModel; the launcher lists it without a handler and
    without a warning, so the problem line is this script's own judgement. The template's
    button is rendered once per placeholder row (three, isolated) and must be one row."""
    code, out, _, _ = render(FIXTURES / "listeners-mvvm.zul", "--listeners")
    fails = []
    if code != 0:
        return [f"listeners-mvvm: expected exit 0, got {code}\n{out}"]
    problems, rows = listener_lines(out, "!"), listener_lines(out, "-")
    if not any("@command('sav')" in p and "line 11" in p for p in problems):
        fails.append(f"listeners-mvvm: no problem for @command('sav') at line 11; "
                     f"problems: {problems}")
    if any("'save'" in p or "'pick'" in p for p in problems):
        fails.append(f"listeners-mvvm: a wired command was reported as a problem: {problems}")
    picks = [r for r in rows if "@command('pick')" in r]
    if len(picks) != 1 or "×3" not in picks[0]:
        fails.append(f"listeners-mvvm: the template's button should be one row marked ×3; "
                     f"got {picks}")
    return fails


def check_a29c_listeners_is_additive():
    """A29c: without --listeners nothing changes; with it, only the LISTENERS block is added,
    and the JSON report carries it (null when the flag was not passed)."""
    import json
    fails = []
    fixture = str(FIXTURES / "listeners-mvc.zul")
    with tempfile.TemporaryDirectory() as tmp:
        png, report = Path(tmp) / "out.png", Path(tmp) / "r.json"
        _, plain, _ = cli("--launcher-jar", JAR, "--out", str(png),
                          "--report", f"json:{report}", fixture)
        plain_report = json.loads(report.read_text())
        _, out, _ = cli("--launcher-jar", JAR, "--out", str(png), "--listeners",
                        "--report", f"json:{report}", fixture)
        listed_report = json.loads(report.read_text())
    if "LISTENERS" in blocks(plain):
        fails.append("a run without --listeners printed a LISTENERS block")
    if without_block(out, "LISTENERS").strip() != plain.strip():
        fails.append("--listeners changed stdout beyond adding the LISTENERS block")
    if plain_report.get("listeners") is not None:
        fails.append(f"report.listeners should be null without the flag, got "
                     f"{plain_report.get('listeners')!r}")
    listed = listed_report.get("listeners") or {}
    if len(listed.get("problems") or []) != 2 or not listed.get("listing"):
        fails.append(f"report.listeners should carry the 2 problems and the launcher's listing; "
                     f"got keys {sorted(listed)}")
    return fails


def check_a29d_listeners_says_why_it_did_not_list():
    """A29d: when there is nothing to ask, the block says so instead of going silent.

    A launcher this script cannot name (the A23 jar: same entries, different bytes) may
    predate the endpoint, so it is not asked; and an error page has no listeners to list."""
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        altered = Path(tmp) / "zk-preview-launcher.jar"
        altered.write_bytes(Path(JAR).read_bytes())
        with zipfile.ZipFile(altered, "a") as z:
            z.comment = b"contract-test: same entries, different bytes"
        code, out, _, _ = render(FIXTURES / "listeners-mvc.zul", "--listeners", jar=str(altered))
    listing = value(out, "LISTENERS") or ""
    if code != 0 or not listing.startswith("skipped") or "launcher" not in listing:
        fails.append(f"unidentified launcher: expected exit 0 and 'LISTENERS: skipped — "
                     f"launcher ...', got {code} / {listing!r}")
    code, out, _, _ = render(FIXTURES / "render-error.zul", "--listeners")
    listing = value(out, "LISTENERS") or ""
    if code != 1 or "did not render" not in listing:
        fails.append(f"render error: expected exit 1 and 'LISTENERS: skipped — the page did "
                     f"not render', got {code} / {listing!r}")
    return fails


CHECKS = [
    ("usage/no-args        ", check_usage_no_args),
    ("skip/missing-jar     ", check_skip_missing_jar),
    ("A1  golden page      ", check_a1_good_page),
    ("A1b summary counts   ", check_a1b_summary_counts_match_the_blocks_and_the_report_file_equals_stdout),
    ("A1c clean summary    ", check_a1c_clean_page_summary_says_nothing_to_fix),
    ("A1d skip report file ", check_a1d_skip_keeps_its_report_on_disk_too),
    ("A2  render error     ", check_a2_render_error),
    ("A3  layout findings  ", check_a3_layout_findings),
    ("A3  --fail-on-layout ", check_a3_fail_on_layout),
    ("A3b clean page       ", check_a3b_clean_page_has_no_layout_block),
    ("A4  isolated default ", check_a4_isolated_is_the_default),
    ("A4  --run-controllers", check_a4_run_controllers_executes),
    ("A5  failing composer ", check_a5_failing_controller_is_not_a_zul_defect),
    ("A6  controller budget", check_a6_controller_budget),
    ("A7  missing class    ", check_a7_missing_controller_class),
    ("A8  --width honoured ", check_a8_width_is_honoured_verbatim),
    ("A8b --width-from mockup", check_a8b_width_from_a_retina_mockup),
    ("A9  --full-page      ", check_a9_full_page_never_resizes_the_viewport),
    ("A10 literal include  ", check_a10_literal_include_is_resolved),
    ("A10 bound = gap      ", check_a10_bound_include_is_a_silent_gap),
    ("A10 mode inversion   ", check_a10_mode_inversion),
    ("A11 --report json    ", check_a11_json_report_agrees_with_stdout),
    ("A13 jar precedence   ", check_a13_launcher_precedence),
    ("A14 default out = cwd", check_a14_default_out_is_the_cwd),
    ("A15 nested clippers ", check_a15_every_clipping_ancestor_is_measured),
    ("A16 escapes w/ content", check_a16_escapes_parent_needs_something_to_lose),
    ("A17 stable capture   ", check_a17_capture_of_an_animated_page_is_reproducible),
    ("A18 zk engine detected", check_a18_zk_engine_is_recognised_on_a_busy_page),
    ("A19 --probe          ", check_a19_probe_is_additive_and_reports_the_dom),
    ("A19b icon carrier    ", check_a19b_probe_pins_the_icon_carrier_rule),
    ("A19c probe $id       ", check_a19c_probe_resolves_a_zul_id),
    ("A20 --dump-dom       ", check_a20_dump_dom_writes_a_file_and_names_it),
    ("A21 broken icon      ", check_a21_a_broken_icon_is_measured_not_guessed),
    ("A21b icon by weight  ", check_a21b_a_blank_icon_is_caught_when_the_font_stack_is_right),
    ("A22 missing asset    ", check_a22_a_missing_page_asset_is_reported),
    ("A23 unpinned launcher ", check_a23_an_unidentified_launcher_is_not_given_a_version),
    ("A24 model + literals ", check_a24_a_model_beside_literal_rows_is_reported),
    ("A25 setModel literals", check_a25_setmodel_is_seen_only_when_the_controller_runs),
    ("A26 collapsible state", check_a26_collapsible_state_is_enumerated),
    ("A26b no state block  ", check_a26b_a_page_without_one_has_no_state_block),
    ("A26c no-DOM state    ", check_a26c_state_lists_components_with_no_dom),
    ("A27 hidden at paint  ", check_a27_hidden_at_first_paint_is_listed),
    ("A28 classpath file   ", check_a28_a_long_classpath_travels_in_a_file),
    ("A29 listeners MVC    ", check_a29_listeners_mvc),
    ("A29b listeners MVVM  ", check_a29b_listeners_mvvm),
    ("A29c listeners additive", check_a29c_listeners_is_additive),
    ("A29d listeners skipped", check_a29d_listeners_says_why_it_did_not_list),
    ("A30 --click          ", check_a30_click_runs_client_side_and_names_server_events),
    ("A31 rows out of view ", check_a31_rows_out_of_view_needs_a_short_cut_no_scrollbar_shows),
    ("A32 disabled + empty ", check_a32_disabled_and_empty_are_listed_after_hidden),
    ("A33 browser killed   ", check_a33_browser_is_killed_not_closed),
    ("A34 project zk.xml   ", check_a34_project_zk_xml_is_named_and_its_failure_reported),
    ("A35 ellipsis edge    ", check_a35_an_ellipsis_box_is_measured_at_its_content_edge),
    ("A36 next state       ", check_a36_next_asks_for_the_unreached_state),
    ("A36b next targets   ", check_a36b_next_names_a_few_distinct_actionable_targets),
    ("A37 bindings         ", check_a37_bindings_reports_each_problem),
    ("A37b bindings clean  ", check_a37b_bindings_quiet_when_nothing_is_wrong),
    ("A37c bindings old jar", check_a37c_bindings_skipped_on_an_older_launcher),
    ("A37d bindings errpage", check_a37d_no_bindings_on_an_error_page),
    ("A38 binding forms    ", check_a38_taught_binding_forms_parse_and_compute),
    ("A39 scrolled text    ", check_a39_text_below_a_scrolling_body_is_not_clipped),
    ("A40 hidden selectors ", check_a40_hidden_lines_carry_selectors_the_flags_accept),
    ("A41 low contrast     ", check_a41_low_contrast_is_measured_per_colour_pair),
    ("A42 covered content  ", check_a42_content_under_a_painted_positioned_box_is_covered),
    ("A43 below the fold   ", check_a43_titled_sections_below_the_first_screen_are_reported),
    ("A44 live clicks+typing", check_a44_clicks_and_typing_reach_the_controller_on_a_live_render),
    ("A44b isolated steps  ", check_a44b_an_isolated_render_keeps_the_server_event_row),
    ("A44c --type syntax   ", check_a44c_type_spec_splits_at_the_first_equals_outside_brackets),
    ("A45 $id + combinator ", check_a45_a_zul_id_can_be_followed_by_a_combinator),
    ("A46 ZUL-style locator", check_a46_zul_style_locators_resolve_against_the_widget_tree),
    ("A47 text= locator    ", check_a47_a_text_locator_clicks_the_control_that_reads_that),
    ("A48 miss suggestions ", check_a48_a_miss_names_locators_that_would_match),
    ("A49 cut rows         ", check_a49_rows_cut_by_a_scroll_container_with_no_cue_are_reported),
    ("A50 small target     ", check_a50_a_click_area_under_24_px_is_reported),
    ("A51 flat buttons     ", check_a51_same_looking_filled_buttons_in_one_group_are_an_informational_finding),
    ("A52 typed read-back  ", check_a52_a_typed_value_the_page_threw_away_is_not_ok),
    ("A53 cell ellipsis    ", check_a53_a_child_that_makes_a_cell_draw_an_ellipsis_is_reported),
    ("A54 main action fold ", check_a54_a_main_action_below_the_first_screen_is_an_informational_finding),
    ("A55 empty fill       ", check_a55_a_box_left_mostly_empty_is_an_informational_finding),
    ("A56 --select         ", check_a56_select_chooses_from_every_kind_of_dropdown),
    ("A57 --drag           ", check_a57_drag_drops_a_card_on_a_droppable_and_the_server_hears_it),
    ("A58 select/drag specs", check_a58_select_and_drag_specs_split_outside_brackets),
    ("A59 popup covers     ", check_a59_a_popup_over_the_next_control_is_reported_and_one_beside_it_is_not),
    ("A60 feedback far     ", check_a60_a_message_far_from_the_step_or_out_of_view_is_reported_and_one_beside_it_is_not),
    ("A61 label control    ", check_a61_type_and_select_reach_the_control_a_label_names),
    ("A62 miss by label    ", check_a62_a_missed_type_or_select_suggests_the_controls_of_that_kind_by_label),
    ("A63 cut by fold      ", check_a63_a_main_action_cut_by_the_fold_is_a_defect_and_one_wholly_on_screen_is_not),
    ("A64 click blocked    ", check_a64_a_control_whose_centre_another_element_lies_on_is_reported_and_one_clear_of_it_is_not),
    ("A65 cut placeholder  ", check_a65_a_cut_placeholder_is_clipped_text),
    ("A66 replace web file ", check_a66_replace_swaps_a_docroot_file_without_touching_the_project),
    ("A67 replace java     ", check_a67_replace_compiles_a_java_copy_ahead_of_the_project_class),
    ("A68 bound text cut   ", check_a68_cut_binding_placeholder_is_marked_and_not_judged_for_contrast),
]

# A12, the exit-code map, has no check of its own on purpose: 0, 1, 2, 3 and 4 are each already
# asserted above (A1, A2, skip/missing-jar, usage/no-args, A3 --fail-on-layout). A separate row
# would re-run five renders to prove what is already proven.


def main():
    global JAR
    JAR = os.environ.get("ZUL_WRITER_LAUNCHER_JAR", "")
    if not JAR or not Path(JAR).is_file():
        print("ZUL_WRITER_LAUNCHER_JAR must point at a launcher jar.\n"
              "Build one with:  ./gradlew :zk-preview-launcher:releaseLauncher   (in the zkidea repo)",
              file=sys.stderr)
        return 3
    if hashlib.sha256(Path(JAR).read_bytes()).hexdigest() != LAUNCHER_SHA256:
        # Measured: a local 2.1.0 build failed A28, A29, A29b, A29c and A34, which all pass on
        # the published 2.0.0. The scripts identify a launcher by its digest alone, so any other
        # bytes are an unidentified build and the features gated on its version stay off.
        print(f"note: {JAR} is not the pinned launcher {LAUNCHER_VERSION} release (its digest "
              f"differs), so the scripts treat it as an unidentified build: checks of the "
              f"version-gated features (classpath file, --listeners, zk.xml status) will fail.\n"
              f"      Point ZUL_WRITER_LAUNCHER_JAR at the published {LAUNCHER_VERSION} jar for a "
              f"clean baseline.", file=sys.stderr)

    failed = 0
    for name, check in CHECKS:
        try:
            fails = check()
        except subprocess.TimeoutExpired:
            fails = [f"timed out after {RENDER_TIMEOUT}s"]
        if fails:
            failed += 1
            print(f"FAIL   {name}")
            for line in fails:
                for physical in line.splitlines():
                    print(f"         {physical}")
        else:
            print(f"ok     {name}")

    print("-" * 60)
    print(f"{len(CHECKS)} checks | {failed} failed")
    print("Result: " + ("✗ contract broken" if failed else "✓ CLI contract holds"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
