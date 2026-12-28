"""The stdout `KEY: value` contract."""

import re

from .common import is_informational


LAYOUT_PRINT_CAP = 25       # spec P1-3: cap the printed list, never truncate silently


# What to do about a LAYOUT finding, printed under it. Rules absent here (cell-ellipsis,
# empty-fill, literal-rows-discarded) already end their own detail with the remedy.
LAYOUT_FIXES = {
    "clipped-text": "widen the box, allow wrapping, or shorten the text; in a grid or listbox cell "
                    "use <grid sclass=\"wrap-cells\"> with .wrap-cells .z-row-content, "
                    ".wrap-cells .z-listcell-content { white-space: normal; text-overflow: clip; }",
    "zero-size": "give it a height/vflex, or remove the width: 0 rule",
    "escapes-parent": "give the parent room, or stop the child overflowing",
    "viewport-overflow": "drop the fixed width on the named element",
    "rows-out-of-view": "give the component room for its rows (rows, vflex, a taller height), or "
                        "make the list long enough that it plainly scrolls",
    "icon-not-rendered": "move the icon class to a carrier that keeps the icon font (iconSclass, or "
                         "a plain container), or raise the icon rule's specificity",
    "low-contrast": "darken the text or lighten the background until the pair reaches the ratio",
    "covered-content": "give the content room (padding or margin equal to the bar's height, or put "
                       "the bar in a region of its own), or move the bar",
    "popup-covers": "open the popup where nothing is, e.g. Clients.showNotification(msg, \"info\", "
                    "ref, \"start_center\", 3000); or write the message into a label of the form",
    "click-blocked": "move the control clear of its neighbour, or lift it (position: relative; "
                     "z-index: 1); a decorative layer that stays on top gets pointer-events: none",
    "feedback-far": "put the answer where the user acted: an inline label beside the control, or "
                    "Clients.showNotification anchored to it; keep page-level messages in a "
                    "region that stays in view",
    "below-fold": "if key, move it up or give its scroll container more height; a main action "
                  "belongs on the first screen (or pin it in a south region); if secondary, leave it",
    "cut-rows": "give the container room for its rows, end the visible area on a row boundary, or "
                "add a cue (a count, or paging)",
    "small-target": "enlarge the hit area to 24px (padding, min-width/min-height); for a "
                    "label-less checkbox add a label",
    "flat-buttons": "keep one primary action filled; give the rest sclass=\"z-button-outlined\" or "
                    "\"z-button-text\" (a destructive one z-button-outlined-error)",
}
PROMPT_TAG = "[prompt]"   # a finding to weigh, not a defect (common.is_informational)


# --- Output --------------------------------------------------------------

def emit(key, value):
    print(f"{key}: {value}")


def zul_id_hint(selector):
    """For a --click or --probe selector that matched nothing: when it ends in a CSS id, that id
    was almost certainly the .zul's, which ZK never puts in the DOM (its DOM ids are generated
    uuids). None when there is nothing better to suggest."""
    found = re.search(r"#([A-Za-z_][\w-]*)$", selector)
    if selector.startswith("$") or not found:
        return None
    return (f"ZK's DOM ids are generated, so a ZUL id is written ${found.group(1)}, "
            f"not {selector}")


def emit_warnings(warnings):
    if warnings:
        emit("WARNINGS", len(warnings))
        for warning in warnings:
            print(f"  - {warning}")


def _visible(text):
    """An icon's ::before content is a private-use codepoint: printed raw it is an empty box
    in the terminal, or nothing at all, so the one line that proves the glyph WAS requested
    would read as proof that it was not. Escaped, it reads \uf0f3 and says what it is."""
    return "".join(c if 32 <= ord(c) <= 126 else f"\\u{ord(c):04x}" for c in text)


def emit_probe(probes):
    """Omitted entirely when --probe was not passed, so a run without it prints exactly what
    it printed before this block existed. A selector that matched nothing still gets its line:
    "0 matches" is an answer -- the component is not in the DOM at all -- and silence is not."""
    if not probes:
        return
    emit("PROBE", f"{len(probes)} selector{'' if len(probes) == 1 else 's'}, "
                  f"{sum(p.get('total', 0) for p in probes)} matches")
    for probe in probes:
        if probe.get("error"):
            print(f"  {probe['selector']}  —  not a usable selector: {probe['error']}")
            continue
        total = probe.get("total", 0)
        shown = probe.get("elements") or []
        print(f"  {probe['selector']}  —  {total} match{'' if total == 1 else 'es'}")
        hint = zul_id_hint(probe["selector"]) if total == 0 else None
        if hint:
            print(f"    {hint}")
        for element in shown:
            rect, styles = element["rect"], element["styles"]
            print(f"    - {element['html']}")
            print(f"      box {rect['w']}x{rect['h']} @ ({rect['x']},{rect['y']})"
                  f" | display {styles['display']} | position {styles['position']}"
                  f" | overflow {styles['overflow']}")
            print(f"      font-family {styles['fontFamily']} | color {styles['color']}"
                  f" | background-color {styles['backgroundColor']}")
            print(f"      width {styles['width']} | height {styles['height']}"
                  f" | flex {styles['flex']}")
            if element.get("before"):
                print(f"      ::before content {_visible(element['before']['content'])}"
                      f" | ::before font-family {element['before']['fontFamily']}")
        # Never a silent truncation, for the same reason the LAYOUT block says so.
        if total > len(shown):
            print(f"    ... and {total - len(shown)} more")


def _step_description(step):
    """What the step did, as the CLICKS: row names it: the locator alone for a click."""
    action, selector = step.get("action"), step["selector"]
    if action in ("type", "select"):
        return f"{action} {selector} = {step['text']}"
    if action == "drag":
        return f"drag {selector} => {step['target']}"
    return selector


def emit_clicks(clicks, measured=None):
    """Omitted entirely when neither --click nor --type was passed. Printed before LAYOUT because it says
    which state every later block was measured in: the image and the findings are of the page
    after these clicks, not of its first paint. `measured` is the SUMMARY: text; it is repeated on
    this line because writers filter a step run with `grep -A4 CLICKS`, which drops SUMMARY: and
    LAYOUT: both -- a popup covering a field went unread that way."""
    if not clicks:
        return
    emit("CLICKS", f"{len(clicks)} before the capture -- the image and every block below show "
                   f"the page after them" + (f"; measured after them: {measured}" if measured else ""))
    width = max(len(c["result"]) for c in clicks)
    for click in clicks:
        target = _step_description(click)
        line = f"  - {click['result'].ljust(width)} | {target}"
        if click.get("detail"):
            line += f" | {click['detail']}"
        print(line)


def emit_layout(layout):
    """Omitted entirely when there is nothing to report, so a clean page prints exactly
    what it printed before this block existed."""
    findings = layout.get("findings") or []
    if not findings:
        return
    total = layout.get("total", len(findings))
    emit("LAYOUT", f"{total} findings")
    shown = findings[:LAYOUT_PRINT_CAP]
    rule_width = max(len(f["rule"]) for f in shown)
    for finding in shown:
        tag = f"  {PROMPT_TAG}" if is_informational(finding) else ""
        print(f"  - {finding['rule'].ljust(rule_width)} | {finding['locator']} | "
              f"{finding['detail']}{tag}")
        if finding["rule"] in LAYOUT_FIXES:
            print(f"    fix: {LAYOUT_FIXES[finding['rule']]}")
    # Never a silent truncation: the header counts every finding, so the difference
    # has to be accounted for on its own line.
    if total > len(shown):
        print(f"  ... and {total - len(shown)} more")
