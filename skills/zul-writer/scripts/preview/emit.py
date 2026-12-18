"""The stdout `KEY: value` contract."""

import re


LAYOUT_PRINT_CAP = 25       # spec P1-3: cap the printed list, never truncate silently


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
        print(f"  - {finding['rule'].ljust(rule_width)} | {finding['locator']} | "
              f"{finding['detail']}")
    # Never a silent truncation: the header counts every finding, so the difference
    # has to be accounted for on its own line.
    if total > len(shown):
        print(f"  ... and {total - len(shown)} more")
