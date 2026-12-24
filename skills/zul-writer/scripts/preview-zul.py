#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.44"]
# ///
"""
ZUL Preview — render a .zul file to a PNG.

USAGE

  uv run preview-zul.py [options] <file.zul>

  uv run preview-zul.py src/main/webapp/index.zul             # simplest form: detect everything
  uv run preview-zul.py --out shots/page.png page.zul         # somewhere other than ./page-preview.png
  uv run preview-zul.py --debug page.zul                      # diagnostics on stderr; try this on ANY failure
  uv run preview-zul.py --webapp src/main/webapp page.zul     # the docroot was guessed wrong
  uv run preview-zul.py --classpath "$(cat cp.txt)" page.zul  # skip Maven/Gradle resolution entirely
  uv run preview-zul.py --full-page --width 1440 page.zul     # wider / whole-page capture

`uv run` is the recommended form: uv reads the PEP 723 metadata above and provides
`playwright` in an ephemeral environment. uv supplies the Python package only, never a
browser — which is why this drives the system Chrome or Edge rather than a Playwright-managed
one. Plain `python3 preview-zul.py` also works where playwright is already installed.

OPTIONS worth knowing, and when to reach for one

  -o/--out PNG     where to write the image (default: ./<name>-preview.png, in the
                   current directory)
  --debug          dump the resolved classpath entry by entry, every helper command line
                   with its exit code and output, and the renderer's own stdout/stderr —
                   all on stderr. stdout stays exactly the same contract either way, so
                   this is always safe to add. The first thing to try on a failure.
  --webapp DIR     docroot to serve the .zul relative to — reach for it when the DOCROOT:
                   line reports a fallback rule, or the .zul sits outside the project
  --classpath CP   os-path-separated jars/dirs, taken verbatim; no build tool is run
  --project DIR    where to start looking for pom.xml / build.gradle
  --zk-version V   stock-ZK version for a .zul in no project (a -jakarta suffix selects
                   the jakarta servlet variant, e.g. 10.1.0-jakarta; Eval and Beta builds
                   such as 11.0.0-Beta-Eval come from the ZK Evaluation repository)
  --java PATH      the JVM to render with, if the auto-detected one is wrong
  --refresh        ignore the cached classpath and resolve it again
  --run-controllers
                   run the project's real Composers and ViewModels, so bound values,
                   model-bound rows and anything a composer fills are the real thing.
                   This EXECUTES ARBITRARY PROJECT CODE from the resolved classpath, so
                   it is off by default. Pass it for a page whose controller you wrote.
  --controller-timeout N
                   wall-clock budget for a --run-controllers render (default 10s); on
                   expiry the page is rendered again isolated and the run still succeeds
  --probe SELECTOR every element matching this CSS selector, as the browser rendered it:
                   opening tag, measured box, and the computed styles a layout or icon
                   defect turns on. Repeatable. Reach for it when the image shows that
                   something is wrong but not why — it reads the render you already have
                   instead of costing another one.
  --dump-dom       write the whole post-mount DOM beside the PNG (its path with a
                   .dom.html suffix), for when you do not yet know what to --probe
  --listeners      every event listener on the rendered page and the handler it reaches,
                   problems first: a @Listen selector that matches nothing, a forward
                   to a missing target, a @command with no ViewModel method. Reach for
                   it after writing a controller, to prove every button is wired.
                   Adds a LISTENERS: block; the exit code never changes.
  --replace <project file>=<edited copy>
                   render as if the project file were the copy, writing nothing into the
                   project: a docroot file is swapped in a temporary copy of the docroot,
                   a .java source is compiled and put first on the classpath. Repeatable.
                   Adds a REPLACED: line; SUMMARY: starts "variant render". Reach for it to
                   try a fix before making it, or to give a ViewModel data its sample lacks.
  --report json[:<path>]
                   also write this whole run as one JSON object, for a caller that parses
                   rather than reads (default path: the PNG's, with a .json suffix). The
                   text lines below do not change; stdout gains one line, REPORT: <path>.
  also: --launcher-jar --launcher-version --browser-channel --width --height
        --full-page --timeout --fail-on-layout

READING THE RESULT — stdout is one `KEY: value` per line. Branch on the first line:

  STATUS: ok            → open the path on the SCREENSHOT: line and LOOK at the image
  STATUS: render-error  → a real defect in the .zul; PHASE / MESSAGE / LOCATION say where
  SUMMARY: …            → the second line of a render: the count of every block that has
                          content (LAYOUT, HIDDEN, EMPTY, WARNINGS, NEXT …). Every block it
                          names must be read; the whole report is also saved at the path it ends with
  PREVIEW_SKIPPED: …    → no preview was possible, and that is NOT a defect in the .zul.
                          Report it in one line and move on; never describe an image you
                          did not see. The NEXT: line says what would enable it.

WARNINGS: entries are advisory. A 404 on a ZK asset usually means an add-on jar is missing
from the classpath, so the image can look plausible and still be wrong.
`console error:` / `console warning:` entries are what the page's own JavaScript logged.
`ZK client error:` entries are what ZK's client engine put in its on-page error box — it
uses that box rather than the console, so those complaints are only visible there. Both
kinds are deduped and capped; --debug lists every console level, on stderr only.

LAYOUT: entries are what the browser measured, so they are facts rather than opinions —
read them before opening the PNG. The block covers the WHOLE document, not just the
captured region, so a finding may name something the screenshot does not show. It is
omitted when there is nothing to report, and it never changes the exit code unless
--fail-on-layout is passed.

STATE: entries are the opposite kind of thing: an enumeration, never a verdict. It lists
every groupbox, nav, detail and tree branch that can collapse, with the state it actually
shipped in, because whether a collapsed component is correct lives in the mockup and not
in the page. Compare the list against the design; a mismatch is a one-attribute fix
(`open`). Omitted when the page has nothing collapsible.

LISTENERS: (only with --listeners) lists one row per component and event, `! ` lines
first for listeners that can never run, `? ` lines where the launcher could not look (a
class not on the classpath, a computed @command name). A line number appears when ZK
recorded one or the component's id occurs once in the .zul. Rows that differ only in
their position collapse into one with a count -- under isolation a model-bound grid
renders three placeholder rows, so its template's listeners would otherwise repeat.

PROBE: and DOM: are the rendered DOM, and they exist because the served response is not
it: ZK sends a `zkmx([...])` bootstrap that restates the .zul, and the client engine builds
the real markup afterwards. So the class names, the fonts and the boxes only exist in the
browser. An empty box where an icon belongs, a component you cannot find, a colour nobody
asked for, a width that is not the one you set — --probe answers all four from the render
already in hand. Neither block appears unless its flag was passed.

The text lines are the contract, with or without --report. `REPORT: <path>` names a
sidecar file carrying this same run as one JSON object — the same facts, no more — for a
caller that parses rather than reads. It is printed only under --report, and it is the
last line printed when it is.

Exit codes:
  0  rendered            STATUS: ok           + SCREENSHOT: <path>
  1  render error        STATUS: render-error — a real defect in the .zul
  2  no preview possible PREVIEW_SKIPPED: <reason> — NOT a defect in the .zul
  3  usage error
  4  layout findings, with --fail-on-layout (never without it)

WHAT THE IMAGE SHOWS

The rendering itself is done by ZK's own DHtmlLayoutServlet inside the launcher, so the
image shows what ZK really produces — but only the FIRST PAINT. What fills that paint
depends on the mode, which the `CONTROLLERS:` line always names:

  CONTROLLERS: skipped (isolated)   the default. No ViewModel, no Composer. Bound values
                                    appear as dimmed placeholder text and model-bound
                                    grids/listboxes show placeholder rows; a bound `src`
                                    is the exception, contributing nothing at all rather
                                    than a placeholder. That is correct behaviour, not a
                                    defect. The project's own classes DO load, so a
                                    <zscript> or use="..." naming one of them runs for real.
  CONTROLLERS: executed             --run-controllers, and the controllers ran. Real bound
                                    values, real model rows, real composer output, no
                                    placeholders anywhere — so a field left blank here is a
                                    real gap in the page or its controller.
  CONTROLLERS: failed → isolated    --run-controllers, but the controllers threw, could not
                                    be loaded, or overran --controller-timeout. The page was
                                    rendered again isolated, so read it under the first set
                                    of rules; WARNINGS names the cause. The exit code stays 0
                                    and the screenshot is still written.

PIPELINE, in execution order. `main()` is this list, one call per step. The order is
load-bearing: no step may do expensive work that a later step can prove unnecessary,
which is why the classpath is resolved before the launcher jar is fetched — an unusable
classpath must exit 2 without touching the network.

  1. Resolve the ZK classpath — explicit / Maven / Gradle / stock-ZK probe POM
  2. Resolve the docroot the .zul is served relative to, and the request path
  3. Find a JDK 17+ (probed, because JAVA_HOME is frequently an older JVM)
  4. Get zk-preview-launcher.jar (cached; else downloaded and SHA-256 verified)
  5. Start the launcher, wait for its PREVIEW_PORT= handshake
  6. Drive headless Chrome (Playwright) at the page, wait for ZK's client engine
     to finish mounting, screenshot
  7. Kill the JVM

CODE LAYOUT. This file is only the entry point; the steps live in the `preview/` package
beside it, one module per concern, and the page scripts handed to the browser are plain
JavaScript under `preview/js/`.

  preview/cli.py           argument parsing and main()
  preview/classpath.py     step 1-2    preview/java.py        step 3
  preview/launcher_jar.py  step 4      preview/launcher.py    step 5
  preview/capture.py       step 6, plus the in-page measurements
  preview/findings.py      literal rows, collapsible state, hidden-at-first-paint
  preview/listeners.py     --listeners
  preview/emit.py          the stdout `KEY: value` contract
  preview/report.py        --report json
  preview/common.py        constants and shared helpers
  _project.py              nearest pom.xml / build.gradle (shared with validate-zul.py)
"""

import atexit
import contextlib
import signal
import sys
import traceback
from pathlib import Path

# The `preview` package and the `_skill_meta` module beside it (which reads the version
# from SKILL.md's frontmatter, so it is written down once for the whole skill) are both
# imported from this script's own directory. sys.path[0] is normally that directory, but
# PYTHONSAFEPATH=1 (and python -P) removes it -- without this line the imports would fail
# there and take the whole run with it.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview import common, report, text_report  # noqa: E402
from preview.cli import main  # noqa: E402
from preview.common import EXIT_SKIPPED, ISSUE_URL, Skipped  # noqa: E402
from preview.report import report_for_skip, write_report  # noqa: E402


if __name__ == "__main__":
    # Unwind through Launcher.__exit__ on Ctrl-C rather than orphaning the JVM.
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(ValueError, OSError):
            signal.signal(sig, lambda *_: sys.exit(130))
    # Everything printed below is also kept on disk beside the PNG (see preview/text_report.py).
    text_report.start_recording_stdout()
    atexit.register(text_report.save_recorded_stdout)
    try:
        sys.exit(main())
    except Skipped as skipped:
        print(f"PREVIEW_SKIPPED: {skipped.reason}")
        if skipped.next_step:
            print(f"NEXT: {skipped.next_step}")
        write_report(report_for_skip(EXIT_SKIPPED, "skipped", report.REPORT_ZUL, skipped.reason,
                                     skipped.next_step))
        if not common.DEBUG:
            print("hint: re-run with --debug to see the resolved classpath, every helper "
                  "command line and the renderer's own output.", file=sys.stderr)
        sys.exit(EXIT_SKIPPED)
    except Exception as unexpected:
        # A bug in this script is NOT a defect in the .zul, so it must not exit 1 —
        # the caller would go and "fix" working markup. Report it as a skip, and always
        # print the traceback: a crash with no traceback is the one failure nobody can
        # act on. The distinctive "internal error" wording is what the CI smoke test
        # greps for, so a crash can still be told apart from a clean skip.
        traceback.print_exc()
        print(f"PREVIEW_SKIPPED: internal error in preview-zul.py — "
              f"{type(unexpected).__name__}: {unexpected}")
        print(f"NEXT: re-run with --debug and report the output (plus the traceback above) "
              f"at {ISSUE_URL}")
        # Suppressed on top of write_report's own guard: this path exists to print a
        # traceback, and a fault in the report must not become the crash it reports.
        with contextlib.suppress(Exception):
            write_report(report_for_skip(
                EXIT_SKIPPED, "skipped", report.REPORT_ZUL,
                f"internal error in preview-zul.py — {type(unexpected).__name__}: {unexpected}",
                f"re-run with --debug and report the output (plus the traceback above) "
                f"at {ISSUE_URL}"))
        sys.exit(EXIT_SKIPPED)
