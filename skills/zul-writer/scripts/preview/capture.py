"""Step 6: drive the browser at the page, wait for ZK to settle, measure and screenshot."""

import contextlib
import os
import signal
import sys
import time
from pathlib import Path

from .common import Skipped, debug, read_js
from .emit import zul_id_hint
from .findings import (DISABLED_COLLECT_CAP, DISABLED_JS, EMPTY_COLLECT_CAP, EMPTY_JS, HIDDEN_COLLECT_CAP,
                       HIDDEN_JS, LITERAL_ROWS_JS, STATE_COLLECT_CAP, STATE_JS, literal_row_findings)
from .locate import locate, suggest
from .steps import represents


# --- Probing the rendered DOM --------------------------------------------
# The LAYOUT audit answers "is this element the wrong size"; a probe answers "why".
# Both read the same post-mount DOM, and that DOM is the only place a ZK page exists as
# markup: the served response is a `zkmx([...])` bootstrap that merely restates the .zul,
# so the class names, the fonts and the boxes all come into being client-side.
PROBE_MATCH_CAP = 10      # elements reported per selector
PROBE_HTML_CAP = 200      # characters of the opening tag per element

PROBE_JS = read_js("probe.js")


def dom_dump_path(args, out_path: Path):
    """None when --dump-dom was not passed; otherwise beside the PNG, which is the rule
    --report json already follows and the only place a caller can predict without being told.

    The flag deliberately takes NO value. An optional one (`nargs="?"`) reads well in a help
    text and is a trap on the command line: `--dump-dom page.zul` is how anyone would type it,
    and argparse hands `page.zul` to the flag as its path, leaving the .zul positional empty
    and the run dead at exit 3. Layer A caught it. --out places the PNG and this together."""
    if not args.dump_dom:
        return None
    return out_path.with_suffix(".dom.html")


# --- Capture -------------------------------------------------------------

# ZK's client engine builds the DOM after load; the served HTML is mostly a loader
# for it. These flags are set at the end of ZK's initial mount pipeline and have been
# stable client API since ZK 5, so this covers ZK 9 and 10 alike. It reads window.zk
# defensively, so it is also false on a page that has no ZK on it at all.
ZK_READY = """() => {
  const z = window.zk;
  return !!z && z.booted === true && z.mounting !== true && !z.loading && z.processing !== true;
}"""

# Every ZK-served page fetches its client engine from under this path, and nothing else does.
# It is what separates "a ZK page still mounting" from "not a ZK page", and it is read from the
# HTML the server sent rather than from the live page -- see capture() for why that matters.
ZKAU_PATH = "/zkau/"


# --- Settling JS-driven animation ----------------------------------------
# Playwright's screenshot(animations="disabled") covers CSS animations and transitions and
# nothing else. A charting library draws its entry animation from requestAnimationFrame onto SVG
# attributes -- zkcharts/Highcharts widens an SVG clip rect over ~1000ms -- so that flag never
# touches it, and until this existed nothing in the wait sequence asked whether the page had
# stopped moving: ZK_READY watches ZK's mount, networkidle watches the network, fonts.ready
# watches fonts. A capture could therefore be of a half-drawn chart, and the LAYOUT audit would
# measure mid-flight geometry as if it were the final page.
#
# Provenance, because it matters for how much to trust this: the symptom was observed during a
# skill evaluation, where one page cost six diagnostic renders before the truncated chart was
# understood. It does NOT reproduce in the fixture suite on this machine -- chart-animation.zul
# settles before the capture either way -- so what is closed here is a race that is real by
# construction rather than a failure reproduced on demand. The regression sample asserts the
# property that matters (two captures, same bytes) instead of the symptom.
#
# Two defences, because neither alone is enough:
#
#   1. ANIMATION_OFF_JS turns the animation off before it can start. Free, and it is the only
#      one that makes the *first* frame final -- which is what the audit needs.
#   2. _settle() refuses to shoot while the pixels are still moving. Costs a little time and
#      knows nothing about any library, so it also covers whatever animates next.

# Injected with add_init_script, so it runs in a fresh document BEFORE any of the page's own
# scripts. That timing is the whole trick, and specifically because of how zkcharts uses
# Highcharts' globals: Charts.src.js snapshots `Highcharts.getOptions()` into its own
# DefaultOptions at module load, and resetOptions() restores that snapshot before every chart
# is built (zkcharts 12.2.0.0 Charts.src.js:50-58, :146-156). Calling setOptions() after the
# page has loaded is therefore erased by the next chart; setting it before the snapshot is
# taken puts `animation: false` INSIDE the snapshot, so every reset restores it.
#
# Highcharts is not present yet at init time, so the assignment itself is what is intercepted.
# The accessor is configurable and keeps the value, so a later reassignment still works and any
# reader sees the real library -- this cannot break a page that has no charts on it.
ANIMATION_OFF_JS = read_js("animation-off.js")

# The still-frame gate. A screenshot is the signature deliberately: the thing being promised is
# that the delivered PNG is reproducible, so comparing PNGs is the promise itself rather than a
# proxy for it. Any cheaper signature -- an attribute scrape, an rAF counter -- would be a guess
# about which properties an animation touches.
#
# Same flags as the real capture (see capture()), so the frames compared are the frames that
# would be delivered. Never full_page: this is the viewport only, which keeps the probe cheap
# on a long page while still catching anything moving above the fold.
SETTLE_INTERVAL_MS = 120     # long enough that a 1s entry animation moves visibly between frames
SETTLE_BUDGET_MS = 2000      # a perpetual animation is capped here and warned about, not waited on


def _settle(page, warnings):
    """Hold until two consecutive frames are identical, or the budget runs out.

    A still page pays one extra viewport screenshot plus one interval -- measured at 260-350ms
    across the fixtures, against renders that take seconds. A page that never settles is captured
    anyway and the caller is TOLD, because a mid-animation image the author knows about costs one
    glance, and one they do not know about cost six diagnostic renders in the evaluation this
    came from.
    """
    started = time.monotonic()
    deadline = started + SETTLE_BUDGET_MS / 1000
    previous = page.screenshot(animations="disabled", caret="hide")
    frames = 1
    while time.monotonic() < deadline:
        page.wait_for_timeout(SETTLE_INTERVAL_MS)
        current = page.screenshot(animations="disabled", caret="hide")
        frames += 1
        if current == previous:
            debug("settle", f"still after {frames} frames, "
                            f"{(time.monotonic() - started) * 1000:.0f} ms")
            return True
        previous = current
    debug("settle", f"still moving after {frames} frames, "
                    f"{(time.monotonic() - started) * 1000:.0f} ms")
    warnings.append(
        f"the page was still changing after {SETTLE_BUDGET_MS}ms — it was captured anyway, so "
        "the image and the LAYOUT findings may show an animation in progress")
    return False


# --- Layout audit --------------------------------------------------------
# What the browser knows exactly and a reader of the PNG has to guess: whether a
# label is one character short, whether a link collapsed to nothing, whether the
# page needs a horizontal scrollbar. Same shape as ZK_READY above — one script
# handed to page.evaluate — and it runs AFTER the screenshot (see capture()), so
# it can never influence the image it is explaining.

LAYOUT_COLLECT_CAP = 200    # bounds the payload crossing the CDP boundary; `total` stays truthful
CONSOLE_WARNING_CAP = 10    # spec P1-4: console findings are "deduped, capped at 10"
ASSET_WARNING_CAP = 10      # one line per missing asset, then a truthful "and N more"
# Deliberately no collect cap beside it. LAYOUT_COLLECT_CAP bounds one payload crossing the
# CDP boundary in a single page.evaluate; console messages arrive one at a time and are
# snipped to one line on arrival, so the dedupe alone bounds memory and the "and N more"
# count stays exactly truthful.

# The rules run in precedence order and a node that produced a finding is `claimed`,
# so one defect yields one line: without that, a width-0 link reports as zero-size AND
# as clipped-text. viewport-overflow is exempt because it is a document-level rule —
# suppressing it because its widest offender was already claimed would throw away the
# one finding that explains a horizontal scrollbar.
LAYOUT_AUDIT_JS = read_js("layout-audit.js")


# --- ZK client error box -------------------------------------------------
# ZK's client engine does NOT log to the console: zk.error() hands the message to
# zk.debugLog (which reaches the console only under zk.debugJS) and then to
# zk.errorPush -> zk._Erbx, which appends a box to document.body
# (zk-10.3.0.1-Eval.jar web/js/zk/index.src.js:35803-35816, :36487-36500). So every
# ZK client complaint — "Unknown widget: ...", "Failed to mount: ...", a missing mold —
# is reachable from the DOM and from nowhere else. This is a read of ZK-internal markup
# with no API contract behind it; treat it as best-effort.
ZK_ERROR_BOX_JS = read_js("zk-error-box.js")


def _one_line(text, limit=200):
    """One line, bounded width — the shape every console / client-error entry prints in.
    `str(e).splitlines()[0]` (the pageerror handler in capture()) is the established idiom
    here, but a console message is frequently one enormous serialized object on a single
    line, so the width bound has to come with it."""
    lines = (text or "").splitlines()
    first = lines[0].strip() if lines else ""
    return first if len(first) <= limit else first[:limit] + "\u2026"


def capture(url, out_path: Path, args, warnings, controllers, layout, state, probes, dom,
            clicks, literal_groups=()):
    """Returns (http_status, error_details_or_None).

    `controllers` is mutated in place (same idiom as `warnings`) with what the launcher
    reported for this render, because it is a property of the response rather than of the
    process: one launcher can serve several pages. `layout` is mutated the same way with
    the DOM audit's result, `probes` with one entry per --probe selector, and `dom` with
    the path --dump-dom was written to (absent when it was not passed, or could not be)."""
    from playwright.sync_api import sync_playwright, Error as PWError, TimeoutError as PWTimeout

    with sync_playwright() as pw:
        browser = None
        tried = []
        for channel in ([args.browser_channel] if args.browser_channel else ["chrome", "msedge"]):
            try:
                browser = pw.chromium.launch(channel=channel, headless=True)
                debug("browser", f"channel {channel}")
                break
            except PWError as e:
                tried.append(f"{channel}: {str(e).splitlines()[0]}")
                debug("browser unavailable", tried[-1])
        if browser is None:
            try:
                browser = pw.chromium.launch(headless=True)   # a Playwright-managed one, if present
                debug("browser", "playwright-managed chromium")
            except PWError:
                raise Skipped(
                    "no headless browser available — ZK renders through client-side JavaScript, "
                    "so a real browser is required.\n  Tried: " + "; ".join(tried),
                    "install Google Chrome or Microsoft Edge, or run:\n"
                    "    uv run --with playwright python -m playwright install chromium",
                )

        try:
            page = browser.new_page(viewport={"width": args.width, "height": args.height})
            # Before page.goto, because add_init_script only reaches documents opened after it
            # is registered. Suppressed on its own: a browser that rejects the script must not
            # cost the caller the render, it just costs them the animation guarantee.
            with contextlib.suppress(Exception):
                page.add_init_script(ANIMATION_OFF_JS)
            page.on("pageerror", lambda e: warnings.append(f"page error: {str(e).splitlines()[0]}"))

            # The console carries what the page's own JavaScript logged — ZK's client engine
            # is not on it (see ZK_ERROR_BOX_JS), which is why there are two collectors.
            # An insertion-ordered dict keyed (level, one-lined text) is both the dedupe and
            # the print order.
            console_seen = {}
            client_errors = []

            def _on_console(msg):
                # Suppressed whole: a malformed console message must never fail a good render.
                with contextlib.suppress(Exception):
                    text = _one_line(msg.text)
                    location = msg.location or {}
                    origin = location.get("url") or ""
                    # The --debug dump is unconditional and covers EVERY level, including the
                    # ones filtered out below — stderr only, so stdout's contract is untouched.
                    debug("console", f"[{msg.type}] {text}"
                          + (f"  ({origin}:{location.get('lineNumber')})" if origin else ""))
                    if msg.type not in ("error", "warning"):
                        return
                    # Chromium reports its own network failures on the console, and they are
                    # not the page complaining: measured, EVERY page emits exactly one of
                    # these — a 404 for /favicon.ico — whose text carries no URL at all, so
                    # keeping them would put a false finding on every clean page. The ones
                    # that matter, ZK's own /zkau/web/ assets, are already reported by the
                    # page.on("response") handler below, with the real URL and advice.
                    if text.startswith("Failed to load resource:"):
                        return
                    # ZK 10 and earlier register a window 'unload' listener in zk.wpd, which
                    # current Chrome reports on every page; ZK 11 replaced it (ZK-6149). It is
                    # the framework's noise, not the page's, so only that origin is dropped.
                    if (text.startswith("Permissions policy violation: unload")
                            and origin.endswith("/js/zk.wpd")):
                        return
                    console_seen[(msg.type, text)] = None

            page.on("console", _on_console)
            missing = []
            # EVERY 4xx/5xx, not only ZK's own /zkau/web/ assets. The narrower filter that used
            # to be here left the tool silent on the case it is most often asked about: an
            # <image src="/img/logo.png"> that does not resolve produced no WARNINGS entry and
            # no console line either -- Chromium reports those as "Failed to load resource:",
            # which the console handler above drops because every page emits one for its
            # favicon. Measured on a three-case fixture: the ~./ asset reported, while a
            # docroot-relative <image> and a native <n:img> both vanished from the output
            # entirely. A blank box in the image with nothing in the text is the worst
            # combination available, because the reader has to guess which of the two it is.
            # The page's own document is excluded: a render error serves the launcher's error
            # page with a 4xx, and reporting that as a missing asset told the reader to go
            # hunting for a path when STATUS/PHASE/MESSAGE and the exit code had already named
            # the real problem. Only subresources belong in this list.
            page.on("response", lambda r: missing.append(r.url) if r.status >= 400
                    and not r.url.endswith("/favicon.ico")
                    and r.url.split("?")[0] != url.split("?")[0] else None)

            timeout_ms = args.timeout * 1000
            debug("GET", url)
            response = page.goto(url, wait_until="load", timeout=timeout_ms)
            status = response.status if response else 0
            live_au = False
            debug("http status", status)

            # The launcher states the controller mode per response (see its README). Absent
            # on a pre-P0-2 jar, which is exactly the case controllers_line has to warn about.
            if response is not None:
                controllers["mode"] = response.header_value("x-zk-preview-controllers")
                failure = response.header_value("x-zk-preview-controller-failure")
                debug("controllers", f"{controllers['mode']} ({failure or 'no failure'})")
                if failure:
                    controllers["failure"] = failure
                    warnings.append(f"controller failure: {failure} -- fix the controller; never hard-code "
                                    f"values into the ZUL to work around it")
                live_au = response.header_value(LIVE_AU_HEADER) == LIVE_AU_VALUE
                controllers["live_au"] = live_au
                debug("server events", "live" if live_au else "not run (no live AU on this render)")

            # Whether this page has a ZK client engine at all is answered from the HTML the
            # server sent, and deliberately not by asking the live page. The question used to be
            # "is window.zk defined within 5s?", and wait_for_function evaluates its predicate on
            # the page's own main thread -- which on a page heavy enough to be worth previewing is
            # saturated at exactly the moment it gets asked. Measured on a page holding one div
            # and one chart: zk.wpd finished downloading at 499ms, window.zk existed at 2.5s, ZK
            # finished mounting 34ms after that, and the main thread was then blocked for 4.6s
            # straight by mounting plus chart construction. The 5s check expired inside that
            # block and reported "no ZK content" about a page that had been fully mounted for
            # seconds -- and then skipped the mount wait below and captured whatever was up.
            #
            # Reading the response body needs no main thread, so a busy page cannot make it lie.
            served = ""
            if response is not None:
                with contextlib.suppress(Exception):
                    served = response.text()
            if ZKAU_PATH in served:
                try:
                    # The caller's whole budget, because "how long does this page take to mount"
                    # has no answer shorter than "as long as it takes". ZK_READY is false while
                    # window.zk is undefined, so the not-loaded-yet case needs no separate gate.
                    page.wait_for_function(ZK_READY, timeout=timeout_ms)
                    debug("zk client engine", "mounted")
                except PWTimeout:
                    warnings.append(f"ZK's client engine did not finish mounting within "
                                    f"{args.timeout}s — captured the page as-is; raise --timeout if the page is "
                                    f"merely slow")
            else:
                # The launcher's error page lands here, and so does any plain HTML: measured 200
                # with /zkau/ for both ZK fixtures, 500 without it for the error page. Capture it
                # as-is rather than failing, and say what was actually observed rather than
                # guessing at which of the two it was.
                debug("zk client engine",
                      "none on this page (the served HTML loads nothing from /zkau/)")
            with contextlib.suppress(PWTimeout):
                page.wait_for_load_state("networkidle", timeout=5000)
            with contextlib.suppress(Exception):
                page.evaluate("() => (document.fonts ? document.fonts.ready : null)")

            details = _scrape_error(page) if status >= 500 else None
            feedback = None
            if details is None and args.steps:
                feedback = _run_steps(page, args.steps, clicks, timeout_ms, live_au)

            # Last of the waits and deliberately so: it is the only one that asks about the
            # pixels rather than about a subsystem. Skipped on the launcher's error page, which
            # is static markup of our own and has nothing to settle.
            if details is None:
                with contextlib.suppress(Exception):
                    _settle(page, warnings)

            out_path.parent.mkdir(parents=True, exist_ok=True)
            # animations/caret disabled so repeated captures are comparable if the
            # caller diffs a before/after pair.
            page.screenshot(path=str(out_path), full_page=args.full_page,
                            animations="disabled", caret="hide")
            debug("screenshot", f"{out_path} ({out_path.stat().st_size} bytes)")

            # After the screenshot for the same reason as the audit below: the PNG is
            # already on disk, so nothing read here can alter the image it explains. Written
            # even on the error page -- that markup is what a reader chasing an error page
            # would want -- and the DOM: line labels it there, exactly as SCREENSHOT: does.
            dom_target = dom_dump_path(args, out_path)
            if dom_target is not None:
                # A dump that cannot be written must not cost the caller a render that
                # worked, so no DOM: line means no dump and the reason goes to stderr,
                # where every diagnostic goes.
                try:
                    dom_target.parent.mkdir(parents=True, exist_ok=True)
                    dom_target.write_text(page.content(), encoding="utf-8")
                    dom["path"] = str(dom_target)
                    debug("dom dump", f"{dom_target} ({dom_target.stat().st_size} bytes)")
                except Exception as failure:
                    print(f"warning: could not write the DOM dump to {dom_target}: {failure}",
                          file=sys.stderr)

            # Deliberately AFTER the screenshot: the PNG is already on disk before
            # anything evaluates in the page, so the audit cannot alter the image it
            # describes. Skipped on the launcher's error page — that is not the user's
            # UI, and measuring it would report defects in our own diagnostic markup.
            # Suppressed wholesale: a bug in the audit must never fail a good render.
            if details is None:
                _measure(page, args, layout, state, probes, client_errors, literal_groups, feedback)

            # Two causes, two remedies, so two shapes. A /zkau/web/ miss is a classpath
            # problem: the jar that would have defined the resource is absent, and the answer
            # is a dependency, not an edit. A docroot miss is a real missing file.
            #
            # Launcher 1.0.3 is what makes the second sentence true. Before it, the render
            # server served .zul pages and /zkau/web/ resources and nothing else -- a png, a
            # css and a js sitting inside the correctly resolved docroot all returned 404 --
            # so every docroot asset was blank by construction and these had to be grouped
            # into one line that told the reader to discount them. They are now genuine
            # findings, reported one per URL because each one names a different file to go
            # and look at. Keep this paired with the pinned LAUNCHER_VERSION: on an older
            # jar passed through --launcher-jar these lines would overstate the case, which
            # is what the digest-mismatch warning above exists to flag.
            zk_misses = [u for u in dict.fromkeys(missing) if "/zkau/web/" in u]
            page_misses = [u for u in dict.fromkeys(missing) if "/zkau/web/" not in u]
            for url_404 in zk_misses:
                warnings.append(f"ZK resource not served: {url_404} — an add-on jar may be "
                                "missing from the classpath, so the image may be misleading")
            for url_404 in page_misses[:ASSET_WARNING_CAP]:
                warnings.append(f"page asset not found: {url_404} — the docroot has no file at "
                                "that path, so it is blank in the image. Check the path first, "
                                "then the DOCROOT: line, since a guessed docroot makes a correct "
                                "path look wrong")
            if len(page_misses) > ASSET_WARNING_CAP:
                warnings.append(f"…and {len(page_misses) - ASSET_WARNING_CAP} more missing page "
                                "assets not listed")

            # P1-4 feeds the EXISTING WARNINGS block: the block order is a contract, so no
            # new block and no new exit code. Ungated on `details`, because on the launcher's
            # error page both collectors are empty by construction — no ZK client engine
            # boots there and the page runs no script of the user's.
            def _append_capped(entry_fn, items, tail_noun):
                for item in items[:CONSOLE_WARNING_CAP]:
                    warnings.append(entry_fn(item))
                # Never a silent truncation (same rule as the LAYOUT: block): whatever the
                # cap dropped is counted on a line of its own.
                dropped = len(items) - CONSOLE_WARNING_CAP
                if dropped > 0:
                    warnings.append(f"... and {dropped} more {tail_noun}")

            # ZK client errors first: a complaint from the client engine outranks a page log
            # line, because it names something that did not render at all.
            _append_capped(lambda msg: f"ZK client error: {msg} -- the page may not have come up despite STATUS: ok; "
                        f"look for a red error panel in the image, and check 404s and the classpath "
                        f"for a missing add-on script before rewriting working markup",
                           list(dict.fromkeys(client_errors)),
                           "in ZK's on-page error box")
            _append_capped(lambda entry: f"console {entry[0]}: {entry[1]}",
                           list(console_seen),
                           "console message(s) (re-run with --debug to see every level)")
            return status, details
        finally:
            _close_browser(browser)


# --- Shutting the browser down ---------------------------------------------
# Measured 2026-12-17 on macOS with Chrome 159 and Playwright 1.66: browser.close() takes
# 10.3 s every time, on any page (a single label too), whatever is closed first and with every
# launch flag tried; msedge takes 5.1 s. The page work before it takes 2.5-3.4 s, so the close was
# three quarters of every render. By then everything the run reports is already on disk or in
# memory, so the browser is killed instead: its pid comes from Chrome's own
# SystemInfo.getProcessInfo, Playwright still removes its temporary profile when the process
# exits, and no helper process outlives it. Anything unexpected falls back to the slow close.
def _close_browser(browser):
    try:
        info = browser.new_browser_cdp_session().send("SystemInfo.getProcessInfo")
        pid = next(p["id"] for p in info["processInfo"] if p["type"] == "browser")
        os.kill(pid, signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)
        debug("browser", f"killed pid {pid}")
    except Exception as e:  # not Chromium, already gone, or no permission: close it the slow way
        debug("browser kill skipped", f"{type(e).__name__}: {e}")
        with contextlib.suppress(Exception):
            browser.close()


# --- Acting before the capture (--click, --type, --select, --drag) ---------------------------
# What happens to an event that reaches for the server depends on the render, and the launcher
# says which per PAGE response (X-ZK-Preview-AU: live, launcher 2.1.0 and later). On a live render
# the desktop is kept and /zkau is handled by ZK itself, so @Listen, @Command and onChange run and
# their smart updates come back. Otherwise (isolated render, controller failure, older launcher)
# the launcher answers an AU request with an empty 200 and runs nothing: measured on launcher 2.0.0
# + ZK 10.2.1, a button whose onClick sets a label posted to /zkau, got 200, and the label never
# changed -- with nothing on the page to say so. A combobox, menu, tab, groupbox, tree item and
# datebox, by contrast, opened or switched entirely client-side and posted nothing. So the one
# thing a result must say is whether the step reached for the server, and whether it was answered.
LIVE_AU_HEADER = "x-zk-preview-au"
LIVE_AU_VALUE = "live"

CLICK_TIMEOUT_MS = 5000      # actionability wait for one click; a hidden target fails here
CLICK_QUIET_MS = 300         # ZK queues an event before posting it; give it time to leave
AU_POLL_MS = 50

READ_BACK_ACTIONS = ("type", "select")
CONTROL_ACTIONS = ("type", "select")   # steps that need a form control, see locate.py
UNREACHABLE_AS = {"click": "clickable", "type": "editable", "select": "clickable",
                  "drag": "draggable"}

# Waiting for the zAu queue to drain right after a click read stale values 20/20 on launcher
# 2.1.0: the answer has not arrived yet, so zAu has nothing in flight. The order that held, 0/20
# stale, is the /zkau response first, then this.
ZK_AU_IDLE = "() => !!window.zAu && !zAu.processing()"

# A typed value is read back once the step has settled: a page whose handler sets the bound
# property to null empties the field after `ok (server)`, and nothing else on the page says so.
READ_BACK_JS = read_js("read-back.js")


DRAG_MOVE_STEPS = 12         # ZK starts a drag after the pointer has moved a few pixels
POPUP_ITEMS = '[class*="-popup"]:visible'   # a combobox's or bandbox's open dropdown


def _act(page, locator, step, destination):
    """What the user does: a click, typing the text and leaving the field so onChange fires,
    choosing an item from a dropdown, or dragging one node onto another."""
    if step.action == "type":
        locator.fill(step.text, timeout=CLICK_TIMEOUT_MS)
        locator.press("Tab", timeout=CLICK_TIMEOUT_MS)
    elif step.action == "select":
        _choose(page, locator, step.text)
    elif step.action == "drag":
        _drag(page, locator, destination)
    else:
        locator.click(timeout=CLICK_TIMEOUT_MS)


def _choose(page, dropdown, label):
    """A native <select> (selectbox, `listbox mold="select"`) takes its option directly; any
    other dropdown is opened with a click and its popup item with that label is clicked."""
    if dropdown.evaluate("node => node.tagName") == "SELECT":
        options = dropdown.locator("option")
        if label not in options.all_inner_texts():
            raise _no_such_item(label, options.all_inner_texts())
        dropdown.select_option(label=label, timeout=CLICK_TIMEOUT_MS)
        return
    dropdown.click(timeout=CLICK_TIMEOUT_MS)
    popup = page.locator(POPUP_ITEMS)
    item = popup.get_by_text(label, exact=True)
    if not item.count():
        raise _no_such_item(label, [line for text in popup.all_inner_texts()
                                    for line in text.splitlines()])
    item.first.click(timeout=CLICK_TIMEOUT_MS)


def _no_such_item(label, offered):
    offered = [" ".join(line.split()) for line in offered if line.strip()]   # ZK pads with nbsp
    return ValueError(f"the dropdown has no item reading {label!r}"
                      + (f" -- it offers: {', '.join(offered)}" if offered else ""))


def _drag(page, source, destination):
    """Mouse down on the source's centre, move to the destination's centre in steps, mouse up."""
    source.scroll_into_view_if_needed(timeout=CLICK_TIMEOUT_MS)
    destination.scroll_into_view_if_needed(timeout=CLICK_TIMEOUT_MS)
    start, end = _centre(source), _centre(destination)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=DRAG_MOVE_STEPS)
    page.mouse.up()


def _centre(locator):
    box = locator.bounding_box(timeout=CLICK_TIMEOUT_MS)
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


class _AuTraffic:
    """The POST /zkau requests the page has sent, and which of them are still unanswered."""

    def __init__(self, page):
        self.sent = 0
        self.unanswered = set()
        page.on("request", self._on_request)
        page.on("requestfinished", self._on_answered)
        page.on("requestfailed", self._on_answered)

    def _on_request(self, request):
        if request.method == "POST" and ZKAU_PATH.rstrip("/") in request.url:
            self.sent += 1
            self.unanswered.add(request)

    def _on_answered(self, request):
        self.unanswered.discard(request)

    def wait_answered(self, page, timeout_ms):
        """False when a request is still unanswered after the budget."""
        deadline = time.monotonic() + timeout_ms / 1000
        while self.unanswered and time.monotonic() < deadline:
            page.wait_for_timeout(AU_POLL_MS)
        return not self.unanswered


def _run_steps(page, steps, clicks, timeout_ms, live_au):
    """Run each --click / --type / --select / --drag step in order, appending one result per step. Never raises:
    a step that cannot happen is a result to report, not a reason to lose the render.

    Returns what the feedback-far rule needs after the audit (see _feedback_after), or None when
    the last step did not run."""
    from playwright.sync_api import TimeoutError as PWTimeout

    traffic = _AuTraffic(page)
    feedback = None
    for number, step in enumerate(steps, start=1):
        result = {"action": step.action, "selector": step.selector, "text": step.text,
                  "target": step.target, "result": "ok", "detail": None, "readBack": None,
                  "candidates": []}
        mark = str(len(clicks))
        try:
            target = locate(page, step.selector, mark, purpose=_control_purpose(step))
            destination = (locate(page, step.target, mark + "-target")
                           if target is not None and step.action == "drag" else None)
            missed = _missed_selector(step, target, destination)
            if missed:
                result.update(result="no match", detail=_miss_detail(missed))
                _add_suggestions(page, missed, result, purpose=_control_purpose(step))
                clicks.append(result)
                continue
            sent_before = traffic.sent
            if number == len(steps):
                feedback = _snapshot_before_last_step(page, steps, number, mark, destination)
            _act(page, target.first, step, destination and destination.first)
            page.wait_for_timeout(CLICK_QUIET_MS)
            if traffic.sent > sent_before:
                _report_server_event(page, result, traffic, timeout_ms, live_au)
            with contextlib.suppress(PWTimeout):
                page.wait_for_function(ZK_READY, timeout=timeout_ms)
            with contextlib.suppress(PWTimeout):
                page.wait_for_load_state("networkidle", timeout=2000)
            if step.action in READ_BACK_ACTIONS:
                _report_read_back(page, step, result, mark)
        except PWTimeout:
            result.update(result="failed", detail=f"not {UNREACHABLE_AS[step.action]} within "
                                                  f"{CLICK_TIMEOUT_MS // 1000}s (hidden, covered "
                                                  f"or disabled)")
            _add_suggestions(page, step.selector, result)
        except Exception as failure:
            result.update(result="failed", detail=str(failure).splitlines()[0])
            _add_suggestions(page, step.selector, result)
        debug(step.action, f"{step.selector}: {result['result']}")
        clicks.append(result)
    return feedback


def _snapshot_before_last_step(page, steps, number, mark, destination):
    """Stash what the page shows, for the feedback-far rule to diff against once the last step
    has settled. The spot the user acts on is the control clicked or typed into, and for a drag
    the node it is dropped on. Returns the audit's `feedback` argument for the diff, or None when
    the snapshot could not be taken."""
    acted_on = mark + "-target" if destination is not None else mark
    echoed = [step.text.strip() for step in steps if step.text and step.text.strip()]
    with contextlib.suppress(Exception):
        page.locator(f'[data-preview-click="{acted_on}"]').first.scroll_into_view_if_needed(
            timeout=CLICK_TIMEOUT_MS)
        page.evaluate(LAYOUT_AUDIT_JS, {"collectCap": 0, "fullPage": False,
                                        "feedback": {"phase": "before", "targetMark": acted_on}})
        return {"phase": "after", "step": f"step {number}: --{steps[-1].action}", "echoed": echoed}
    return None


def _missed_selector(step, target, destination):
    """The locator of the step that matched nothing, or None."""
    if target is None:
        return step.selector
    if step.action == "drag" and destination is None:
        return step.target
    return None


def _report_read_back(page, step, result, mark):
    """Read the typed or chosen field after the round trip. A message in ZK's error box is a
    rejection; a value that is not what was typed (see steps.represents) was changed or thrown
    away by the page. Either replaces an `ok` that would read as "the page took it". A dropdown
    whose input does not show the choice (a bandbox) has nothing to compare."""
    read = page.evaluate(READ_BACK_JS, {"mark": mark})
    if read is None:
        return
    result["readBack"] = read["value"]
    if read["rejected"]:
        result.update(result="rejected", detail=read["rejected"])
    elif read["showsChoice"] and not represents(step.text, read["value"]):
        did = "typed" if step.action == "type" else "chose"
        result.update(result="value changed",
                      detail=f"{did} {step.text!r}, the field reads {read['value']!r} after the round trip")


def _miss_detail(selector):
    hint = zul_id_hint(selector) or (
        "a widget that starts visible=false or that a handler creates is on the page only after "
        "the step that shows it; steps run in command-line order"
        if selector.startswith("$") else None)
    return "nothing on the page matches it" + (f" -- {hint}" if hint else "")


def _control_purpose(step):
    """"type" or "select" for a step that acts on a form control, else None."""
    return step.action if step.action in CONTROL_ACTIONS else None


def _add_suggestions(page, selector, result, purpose=None):
    """Name locators that would match something close, so the writer can retry once correctly."""
    result["candidates"] = suggest(page, selector, purpose)
    if result["candidates"]:
        result["detail"] += " -- try: " + ", ".join(result["candidates"])


def _report_server_event(page, result, traffic, timeout_ms, live_au):
    """The step sent an event to the server. On a live render wait for its answer, then for ZK to
    apply it, so the image shows the handler's effect; elsewhere say that nothing ran."""
    from playwright.sync_api import TimeoutError as PWTimeout

    if not live_au:
        result.update(result="server event",
                      detail="the event was sent to the server, which this render does not run: "
                             "whatever its handler would change is not shown")
    elif not traffic.wait_answered(page, timeout_ms):
        result.update(result="server event",
                      detail=f"no response within {timeout_ms // 1000}s: the image may not show "
                             f"the handler's effect")
    else:
        with contextlib.suppress(PWTimeout):
            page.wait_for_function(ZK_AU_IDLE, timeout=timeout_ms)
        result.update(result="ok (server)")


def _measure(page, args, layout, state, probes, client_errors, literal_groups, feedback):
    """Read the settled DOM after the screenshot: layout audit, literal rows, collapsible
    and hidden state, ZK's client error box and the --probe selectors. Each read mutates
    the dict/list it is handed, and each is suppressed on its own, so one failing read
    never costs the caller the others or the render."""
    with contextlib.suppress(Exception):
        started = time.monotonic()
        audited = page.evaluate(LAYOUT_AUDIT_JS, {"collectCap": LAYOUT_COLLECT_CAP,
                                                  "fullPage": bool(args.full_page),
                                                  "feedback": feedback})
        layout["total"] = audited["total"]
        layout["findings"] = audited["findings"]
        debug("layout", f"{audited['total']} findings in "
                        f"{(time.monotonic() - started) * 1000:.0f} ms")
        # page.screenshot(full_page=True) stitches; it does not resize the
        # browsing context. So this always equals --width x --height, which
        # is what the SIZE: line reports and what the findings are read against.
        debug("layout viewport",
              f"{audited['viewport']['w']}x{audited['viewport']['h']}")

    # Same block, same suppression, but a separate evaluate: this one is the
    # only rule that needs a question from the .zul, so it has nothing to ask
    # when the file declared no literal rows -- the common case, and it costs
    # nothing there. Appended to the audit's findings rather than given a block
    # of its own, because a reader told to "read the LAYOUT block first" should
    # not have to learn a second place to look.
    if literal_groups:
        with contextlib.suppress(Exception):
            verdicts = page.evaluate(LITERAL_ROWS_JS, literal_groups)
            extra = literal_row_findings(literal_groups, verdicts)
            layout.setdefault("findings", []).extend(extra)
            layout["total"] = layout.get("total", 0) + len(extra)
            debug("literal rows", f"{len(extra)} finding(s) from "
                                  f"{len(literal_groups)} component(s)")

    # Its own evaluate and its own block, because these are not findings: the
    # LAYOUT block is things the browser measured as wrong, and a collapsed
    # groupbox is not wrong, it is a fact someone has to compare with the design.
    # Same suppression as the audit -- a bug in the enumeration must never cost
    # the caller a render that worked.
    with contextlib.suppress(Exception):
        enumerated = page.evaluate(STATE_JS, STATE_COLLECT_CAP)
        state["total"] = enumerated["total"]
        state["open"] = enumerated["open"]
        state["items"] = enumerated["items"]
        debug("collapsible", f"{enumerated['total']} component(s)")
    with contextlib.suppress(Exception):
        state["hidden"] = page.evaluate(HIDDEN_JS, HIDDEN_COLLECT_CAP)
        debug("hidden", f"{state['hidden']['total']} component(s)")
    with contextlib.suppress(Exception):
        state["disabled"] = page.evaluate(DISABLED_JS, DISABLED_COLLECT_CAP)
        debug("disabled", f"{state['disabled']['total']} control(s)")
    with contextlib.suppress(Exception):
        state["empty"] = page.evaluate(EMPTY_JS, EMPTY_COLLECT_CAP)
        debug("empty", f"{state['empty']['total']} component(s)")

    # After the screenshot for the same reason as the audit above — the PNG is
    # already on disk, so nothing evaluated here can alter the image it explains.
    # Skipped on the launcher's error page: that box would be our own diagnostic
    # UI, not the user's. Suppressed wholesale, because a bug in the read must
    # never fail a good render.
    with contextlib.suppress(Exception):
        client_errors.extend(_one_line(m) for m in page.evaluate(ZK_ERROR_BOX_JS))
        debug("client error box", f"{len(client_errors)} message(s)")

    # Last of the three DOM reads, and gated on `details` with the other two: the
    # launcher's error page is not the user's UI, so measuring it would answer a
    # question about our own diagnostic markup. Each selector is suppressed on its
    # own -- one bad selector must not cost the caller the others, nor the render.
    for selector in args.probe:
        found = {"selector": selector, "total": 0, "elements": []}
        with contextlib.suppress(Exception):
            found.update(page.evaluate(
                PROBE_JS, [selector, PROBE_MATCH_CAP, PROBE_HTML_CAP]))
        probes.append(found)
        debug("probe", f"{selector}: {found.get('error') or found['total']}")


def _scrape_error(page):
    """Pull the structured failure out of the launcher's error page. Its CSS class
    names are not locked by a test, so fall back to the visible body text — free
    robustness, since a real browser is already driving the page."""
    def text(selector):
        with contextlib.suppress(Exception):
            locator = page.locator(selector)
            if locator.count():
                return locator.first.inner_text().strip()
        return ""

    details = {"phase": text(".phase") or "UNKNOWN", "message": text("pre.msg"),
               "location": text(".loc"), "trace": text("details.trace pre")}
    if not details["message"]:
        with contextlib.suppress(Exception):
            details["message"] = page.inner_text("body")[:1500].strip()
    return details
