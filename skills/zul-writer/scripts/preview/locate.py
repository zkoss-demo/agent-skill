"""Turn the locator of a --click / --type step into a node on the page, and say what to write
instead when it matches nothing.

A locator is what a ZUL author would say, in five spellings:
  `$id`, `$id <css>`   a ZUL id, optionally followed by CSS inside that widget
  `@radio[label="X"]`  ZK's own client selector over the widget tree (widget names and properties)
  `text=Escalated`     the clickable element whose own text or label reads that
  `radio[label="X"]`   a ZUL-style selector: tried as CSS first, and when that matches nothing,
                       as `@radio[label="X"]` -- so plain CSS keeps meaning what it always did
  anything else        CSS against the rendered DOM

For a --type or --select step (its `purpose`), a locator that lands on something that is not a
form control -- a label, a heading, a cell -- is replaced by the control that text names, so a
writer can say what the user reads: `text=Status` for the field under the label "Status".
The control a label names is, in this order:
  1. the element its HTML `for` attribute points at;
  2. else the first form control after the label in its parent, widening to the grandparent and
     so on until one is found -- the next one in the same row, else the first below it in the same
     container.
A form control is a textbox, intbox, decimalbox, doublebox, longbox, datebox, timebox, spinner,
doublespinner, combobox, bandbox, chosenbox, selectbox, a listbox with mold="select", or a plain
HTML input, select or textarea (not a checkbox, radio or button). A --type acts on the text input
inside it, a --select on the dropdown itself. If that control is not the kind the step needs (a
--type on a readonly combobox), the step fails as it would have on the control named by `$id`.
"""

import re
from difflib import SequenceMatcher

from .common import read_js

LOCATE_JS = read_js("locate.js")
WIDGETS_JS = read_js("widgets.js")

TEXT_PREFIX = "text="
MAX_SUGGESTIONS = 5
MIN_SIMILARITY = 0.7     # of a quoted word or id in the miss to a widget's label, value or id
TYPE_BONUS = 0.25        # a widget of the component type the miss named ranks first

# Quoted strings, [...], (...) and every `<prefix><name>` are consumed whole, so a name inside
# them is never mistaken for a type selector. A name with no prefix is a type selector.
_TOKEN = re.compile(r'''"[^"]*"|'[^']*'|\[(?:"[^"]*"|'[^']*'|[^\]])*\]|\([^)]*\)'''
                    r'''|(?P<prefix>[@.#:$]?)(?P<name>[A-Za-z_][\w-]*)|.''', re.S)
_ZUL_ID = re.compile(r"^\$([^\s>+~]+)\s*(.*)$", re.S)
_QUOTED = re.compile(r'"([^"]*)"|\'([^\']*)\'')


def to_zk_selector(zul_style):
    """`radio[label="X"] button` -> `@radio[label="X"] @button`."""
    return _TOKEN.sub(lambda m: f"@{m['name']}" if m["name"] and not m["prefix"] else m.group(0),
                      zul_style)


def split_zul_id(selector):
    """(id, css inside the widget) for a `$id ...` locator, else None."""
    found = _ZUL_ID.match(selector)
    return (found.group(1), found.group(2)) if found else None


def locate(page, selector, mark, purpose=None):
    """A Playwright locator for the node the selector names, or None when nothing matches. A CSS
    error is raised only when the ZUL-style reading finds nothing either. `purpose` is "type" or
    "select" for a step that needs a form control (see the module doc), else None."""
    from playwright.sync_api import Error as PlaywrightError

    if selector.startswith(TEXT_PREFIX):
        return _marked(page, mark, purpose, kind="text", text=selector[len(TEXT_PREFIX):])
    if selector.startswith("@"):
        return _marked(page, mark, purpose, kind="zk", selector=selector)
    zul_id = split_zul_id(selector)
    if zul_id:
        name, rest = zul_id
        return (_marked(page, mark, purpose, kind="id-css", name=name, rest=rest)
                or (rest and _marked(page, mark, purpose, kind="zk",
                                     selector=f"${name} {to_zk_selector(rest)}"))
                or None)
    css_error = None
    try:
        plain = page.locator(selector)
        if plain.count():
            return _named_control(page, plain, mark, purpose)
    except PlaywrightError as invalid:
        css_error = invalid
    found = _marked(page, mark, purpose, kind="zk", selector=to_zk_selector(selector))
    if found is None and css_error:
        raise css_error
    return found


def _marked(page, mark, purpose, **target):
    if not page.evaluate(LOCATE_JS, {"mark": mark, "purpose": purpose, **target}):
        return None
    return page.locator(f'[data-preview-click="{mark}"]')


def _named_control(page, plain, mark, purpose):
    """What a CSS match stands for: itself, or -- for a --type / --select that landed on a label --
    the control that label names."""
    if not purpose:
        return plain
    plain.first.evaluate("(node, mark) => node.setAttribute('data-preview-click', mark)", mark)
    return _marked(page, mark, purpose, kind="marked")


def suggest(page, selector, purpose=None):
    """Up to MAX_SUGGESTIONS locators for widgets close to what the missed selector asked for. A
    missed --type / --select (`purpose`) is answered with the form controls of that kind on the
    page when there are any; see suggest_controls."""
    from playwright.sync_api import Error as PlaywrightError

    try:
        if purpose:
            controls = suggest_controls(selector, page.evaluate(LOCATE_JS, {"kind": "controls"}), purpose)
            if controls:
                return controls
        widgets = page.evaluate(WIDGETS_JS)
    except PlaywrightError:
        return []
    return suggest_locators(selector, widgets)


def suggest_controls(selector, controls, purpose):
    """Locators of the controls a --type (typable ones) or --select (selectable ones) could have
    meant, in document order but those closest to the missed selector's words first. A control is
    spelled by the label that names it -- `text=Status`, what the user reads -- else by its `$id`;
    a control with neither cannot be named and is left out."""
    needles = _needles(selector, known_ids={c["id"] for c in controls})
    fitting = [c for c in controls if c["typable" if purpose == "type" else "selectable"]]
    spelled = [(c, f"{TEXT_PREFIX}{c['label']}" if c["label"] else f"${c['id']}" if c["id"] else None)
               for c in fitting]
    named = sorted((pair for pair in spelled if pair[1]),
                   key=lambda pair: -_closeness(needles, pair[0]))
    return list(dict.fromkeys(locator for _, locator in named))[:MAX_SUGGESTIONS]


def suggest_locators(selector, widgets):
    """Rank the on-screen widgets by how close their id, label or value is to a quoted word or
    id in the selector, plus a bonus for the component type it named; with no word to compare,
    the widgets of the named types. Each is spelled the ways a writer can use: `$id`, then
    `@name[label="..."]`."""
    types = {m["name"] for m in _TOKEN.finditer(selector) if m["name"] and m["prefix"] in ("", "@")}
    needles = _needles(selector, known_ids={w["id"] for w in widgets})
    scored = []
    for widget in widgets:
        if not widget["shown"]:
            continue
        bonus = TYPE_BONUS if widget["name"] in types else 0
        closeness = max((_similarity(needle, field) for needle in needles
                         for field in (widget["id"], widget["label"], widget["value"]) if field),
                        default=0)
        if (needles and closeness >= MIN_SIMILARITY) or (not needles and bonus):
            scored.append((closeness + bonus, widget))
    ranked = [w for _, w in sorted(scored, key=lambda pair: -pair[0])]
    locators = [spelling for widget in ranked for spelling in _spellings(widget)]
    return list(dict.fromkeys(locators))[:MAX_SUGGESTIONS]


def _closeness(needles, control):
    return max((_similarity(needle, field) for needle in needles
                for field in (control["label"], control["id"]) if field), default=0)


def _needles(selector, known_ids):
    """The words a miss was looking for: quoted strings, `text=...`, a `$id` or a `#id` -- except
    a `$id` that is on the page, which resolved and so is not what went wrong."""
    quoted = [a or b for a, b in _QUOTED.findall(selector)]
    ids = [m["name"] for m in _TOKEN.finditer(selector)
           if m["name"] and m["prefix"] in ("$", "#") and m["name"] not in known_ids]
    text = [selector[len(TEXT_PREFIX):]] if selector.startswith(TEXT_PREFIX) else []
    return [word.strip() for word in quoted + ids + text if word.strip()]


def _similarity(needle, field):
    needle, field = needle.lower(), field.lower()
    if min(len(needle), len(field)) >= 3 and (needle in field or field in needle):
        return 0.9
    return SequenceMatcher(None, needle, field).ratio()


def _spellings(widget):
    spellings = [f"${widget['id']}"] if widget["id"] else []
    for attribute in ("label", "value"):
        text = widget[attribute]
        if text and '"' not in text:
            spellings.append(f'@{widget["name"]}[{attribute}="{text}"]')
            break
    return spellings
