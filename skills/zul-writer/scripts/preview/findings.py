"""Literal-row, collapsible-state and first-paint findings (hidden, disabled, empty)."""

import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from .common import debug, debug_lines, read_js
from .emit import emit


# --- Literal rows a model discarded --------------------------------------
# The one LAYOUT rule that cannot be answered from the DOM alone, because the defect is
# something the page does NOT contain. Setting a model on a mesh component discards the
# rows spelled out in the markup -- measured on ZK 10.3: a listbox and a grid, under a
# bound model and under a Composer's setModel(), with a full model and with an empty one.
# Four configurations, four times the literal rows were gone, STATUS: ok and not one
# warning. So the page renders correctly while its source keeps rows that claim to show
# data they never show, and whoever edits those rows next will change nothing and not
# know why. Step 5 is a look at the render, and a render is structurally incapable of
# showing this.
#
# Two detectors, because the two halves leave different evidence:
#
#   A  the ZUL carries both `model=` and literal rows. Self-contained, exact, and it
#      fires under isolation too -- the defect is in the source either way.
#   B  the ZUL has literal rows, no `model=`, and not one of those strings reached the
#      page. That is a Composer's setModel(), which lives in a .java file this script
#      never opens. Needs the render, and needs the guards below.
#
# The guards come from measuring what else can legitimately keep a literal row off the
# page (see doc/zk-measured-behaviour.md for the run):
#
#   mold="paging"          only the first pageSize rows render     -> caught by ANY_PRESENT
#   a collapsed tree node  its children do not render               -> caught by ANY_PRESENT
#   an unselected tabpanel its whole subtree is absent from the DOM -> caught by IN_DOM
#   a long scrolling list  renders in full; ZK has no render-on-demand without a model
#
# Detector B additionally requires an `id`, which is not a hedge: setModel() reaches the
# component through @Wire, and @Wire matches the ZUL id. Without one there is nothing to
# look up and nothing to say, so the rule stays quiet rather than guessing.

MESH_ITEMS = {"listbox": {"listitem"}, "grid": {"row"}, "tree": {"treeitem"}}
LITERAL_TEXT_CAP = 20       # per component, in document order -- see below
# Document order matters more than the number: paging shows the FIRST pageSize rows, so
# taking the first N is exactly the slice that proves the literals survived.

_BINDING = re.compile(r"^\s*@\w+\s*\(")     # @load(...), @bind(...), @init(...)
_EL_EXPR = re.compile(r"\$\{")


def _tag(el) -> str:
    """ZUL's default namespace makes every tag `{http://...}listbox` once parsed."""
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) and "}" in el.tag else str(el.tag)


def _literal_strings(item, out):
    """Every fixed string this row would display, skipping any nested mesh component
    (its rows are its own component's business) and any binding or EL expression."""
    for attr in ("label", "value"):
        text = item.get(attr)
        if text and not _BINDING.match(text) and not _EL_EXPR.search(text):
            if text.strip():
                out.append(text.strip())
    if item.text and item.text.strip():
        out.append(item.text.strip())
    for child in item:
        if _tag(child) in MESH_ITEMS:
            continue
        _literal_strings(child, out)


def _literal_rows(component, item_tags):
    """The component's own literal rows, in document order. `<template>` is skipped: the
    rows inside it are the model's renderer, not data."""
    found = []

    def walk(node):
        for child in node:
            tag = _tag(child)
            if tag == "template" or tag in MESH_ITEMS:
                continue
            if tag in item_tags:
                found.append(child)      # not descended into: _literal_strings covers the
                continue                 # nested treeitems of a tree under their ancestor
            walk(child)

    walk(component)
    return found


def literal_row_groups(zul: Path):
    """One entry per mesh component that spells its rows out in the markup.

    Parsing is best-effort by design: a .zul this cannot parse is one validate-zul.py
    would have failed at Layer 1, and a render must never be lost to a rule that only
    adds a finding."""
    try:
        root = ElementTree.parse(str(zul)).getroot()
    except Exception as failure:
        debug("literal rows", f"not parsed: {failure}")
        return []
    groups = []
    for component in root.iter():
        item_tags = MESH_ITEMS.get(_tag(component))
        if not item_tags:
            continue
        strings = []
        for row in _literal_rows(component, item_tags):
            _literal_strings(row, strings)
            if len(strings) >= LITERAL_TEXT_CAP:
                break
        if not strings:
            continue
        groups.append({
            "tag": _tag(component),
            "id": component.get("id") or "",
            "sclass": component.get("sclass") or "",
            "rows": len(_literal_rows(component, item_tags)),
            "item": sorted(item_tags)[0],
            "model": component.get("model") or "",
            "texts": strings[:LITERAL_TEXT_CAP],
        })
    debug_lines("literal rows", [f"{g['tag']}#{g['id'] or '-'}: {g['rows']} row(s), "
                                 f"model={g['model'] or '-'}" for g in groups])
    return groups


# Answers exactly two questions per group, both about presence rather than geometry:
# is the component in the document at all, and did any of its literal strings reach it.
# textContent, not innerText, on purpose -- a component hidden by `visible="false"` still
# holds its text, and "hidden" is not "discarded".
LITERAL_ROWS_JS = read_js("literal-rows.js")


def literal_row_findings(groups, verdicts):
    """The two detectors, applied to what the page reported back."""
    findings = []
    for group, verdict in zip(groups, verdicts):
        locator = group["tag"]
        if group["id"]:
            locator += "#" + group["id"]
        elif group["sclass"]:
            locator += "." + group["sclass"].split()[0]
        rows = f"{group['rows']} literal <{group['item']}>" + ("" if group["rows"] == 1 else "s")
        if group["model"]:
            findings.append({
                "rule": "literal-rows-discarded", "locator": locator,
                "detail": f'{rows} under model="{group["model"]}" — the model replaces them, '
                          f"so they never render. Delete them.",
                "measured": {"rows": group["rows"], "detector": "model-attribute"},
            })
        elif verdict.get("inDom") and not verdict.get("anyPresent"):
            findings.append({
                "rule": "literal-rows-discarded", "locator": locator,
                "detail": f"{rows} are written here but none of them reached the page — a "
                          f"controller set a model, which discards them. Delete them.",
                "measured": {"rows": group["rows"], "detector": "absent-from-dom"},
            })
    return findings


# --- Collapsible state ---------------------------------------------------
# Not findings, and deliberately not in the LAYOUT block: nothing here is wrong. A
# groupbox that ships closed is either exactly what the mockup showed or the opposite
# of it, and no measurement can tell those apart — the intended state exists only in
# the design. So the render ENUMERATES and the comparison stays with whoever holds the
# mockup. That turns "spot the difference against a PNG", which is the check an agent
# quietly skips, into "compare two short lists", which is the one it does not.
#
# Four components, ruled in rather than derived: groupbox, nav, detail, treeitem. Every
# other way a ZK page hides content — an unselected tab, a paged grid, a scrolled region
# — hides it as part of doing its job, and listing those would bury the four that
# genuinely ship in the wrong state.
#
# The state is read from the ZK widget rather than from the DOM, because these four mark
# themselves four different ways. Measured on preview-fixtures/collapsible-state.zul
# against ZK 10.3:
#   groupbox   `z-groupbox-collapsed` on the root when CLOSED, no marker when open
#   nav        `z-nav-open` when OPEN, no marker when closed
#   detail     `z-detail-open` on `.z-detail-outer`, which is not the widget root
#   treeitem   `z-tree-open` / `z-tree-close` on the toggle ICON, not on the item
# One property replaces four conventions, and a theme cannot rename a property.
STATE_PRINT_CAP = 20        # same truthful-tail rule as the LAYOUT block
STATE_COLLECT_CAP = 200     # bounds one payload crossing the CDP boundary; `total` stays exact

STATE_JS = read_js("state.js")


def emit_state(state):
    """Omitted entirely when the page has no collapsible components, so a page without
    one prints exactly what it printed before this block existed."""
    items = state.get("items") or []
    if not items:
        return
    total = state.get("total", len(items))
    opened = state.get("open", sum(1 for i in items if i["state"] == "open"))
    emit("STATE", f"{total} collapsible ({opened} open, {total - opened} closed) -- compare each line "
                  f"with the design; fix a difference with `open` only, and if nothing says which "
                  f"state is wanted, leave it and say so")
    shown = items[:STATE_PRINT_CAP]
    for item in shown:
        print(f"  - {item['state'].ljust(6)} | {item['locator']}")
    # Never a silent truncation: the header counts every one, so the difference is stated.
    if total > len(shown):
        print(f"  ... and {total - len(shown)} more")


# --- Hidden at first paint -------------------------------------------------
# A region shown only once something happens -- a detail pane gated on a selection, a
# "no results" message, a step-2 panel -- is not in the image at all, and nothing about a
# good-looking first paint says so. SKILL.md used to ask the reader to remember that and
# arrange a second render; this block states which components the image is missing, so
# the decision starts from a list instead of from memory.
#
# Read from the widget (isVisible), outermost only: a hidden pane's children are hidden
# with it and would only repeat it. A `visible` expression is quoted from the .zul when
# the component has an id there, because that expression is what a second render has to
# make true.
HIDDEN_PRINT_CAP = 20
HIDDEN_COLLECT_CAP = 200

HIDDEN_JS = read_js("hidden.js")


def _zul_visible_expressions(zul: Path) -> dict:
    """id -> the `visible` attribute as written in the .zul, for the ids that have one."""
    try:
        text = zul.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    found = {}
    for tag in re.finditer(r"<[\w:]+\s[^>]*>", re.sub(r"<!--.*?-->", "", text, flags=re.S)):
        ident = re.search(r'\bid\s*=\s*"([^"]+)"', tag.group(0))
        visible = re.search(r'\bvisible\s*=\s*"([^"]*)"', tag.group(0))
        if ident and visible:
            found[ident.group(1)] = visible.group(1)
    return found


def _selector_notes(item) -> str:
    """` | at '<selector>'` for --click / --probe, and ` | reveal: --click '<selector>' (tab "X")`
    when the client alone can show it. A bare tag name is not something either flag accepts."""
    notes = f" | at '{item['locator']}'" if item.get("locator") else ""
    reveal = item.get("reveal")
    if reveal and reveal.get("locator"):
        label = f' (tab "{reveal["label"]}")' if reveal.get("label") else ""
        notes += f" | reveal: --click '{reveal['locator']}'{label}"
    return notes


def emit_hidden(state, zul: Path, clicked=False):
    """Omitted entirely when nothing is hidden, so most pages print what they always did.
    After --click the image is no longer the first paint, so the header stops calling it that."""
    hidden = state.get("hidden") or {}
    items = hidden.get("items") or []
    if not items:
        return
    total = hidden.get("total", len(items))
    expressions = _zul_visible_expressions(zul)
    when = "after the clicks" if clicked else "at first paint"
    emit("HIDDEN", f"{total} component(s) hidden {when} -- this image does not show them; "
                   f"open them with --click (a tab, a popup's opener, a collapsed caption; a "
                   f"ZUL id is written $id) and render again before judging that layout")
    for item in items[:HIDDEN_PRINT_CAP]:
        locator = (f"{item['tag']}#{item['id']}" if item["id"]
                   else f'{item["tag"]} "{item["text"]}"' if item.get("text") else item["tag"])
        expression = expressions.get(item["id"]) if item["id"] else None
        print(f"  - {locator}" + (f' | visible="{expression}"' if expression is not None else "")
              + _selector_notes(item))
    if total > min(len(items), HIDDEN_PRINT_CAP):
        print(f"  ... and {total - min(len(items), HIDDEN_PRINT_CAP)} more")


# --- Disabled and empty at first paint ---------------------------------------
# Two more facts the first paint cannot show on its own: an action that looks like a button
# but does nothing until something else happens, and a list that is blank because it has no
# rows rather than because it is broken. Facts only -- whether either is a defect depends on
# the design, which is the reader's to compare.
DISABLED_PRINT_CAP = 20
DISABLED_COLLECT_CAP = 200
EMPTY_PRINT_CAP = 20
EMPTY_COLLECT_CAP = 200

DISABLED_JS = read_js("disabled.js")
EMPTY_JS = read_js("empty.js")


def _when(clicked):
    return "after the clicks" if clicked else "at first paint"


def emit_disabled(state, clicked=False):
    """Omitted entirely when nothing is disabled. A locator built from the id does not carry the
    label, so the label is added there; a locator built from the label already says it."""
    disabled = state.get("disabled") or {}
    items = disabled.get("items") or []
    if not items:
        return
    total = disabled.get("total", len(items))
    emit("DISABLED", f"{total} control(s) disabled {_when(clicked)} -- not a defect by itself; ask "
                     f"whether the user can see what will enable each one")
    shown = items[:DISABLED_PRINT_CAP]
    for item in shown:
        label = f' | label="{item["label"]}"' if item["label"] and "[label=" not in item["locator"] else ""
        print(f"  - {item['locator']}{label}")
    if total > len(shown):
        print(f"  ... and {total - len(shown)} more")


def emit_empty(state, clicked=False):
    """Omitted entirely when every grid, listbox and tree has rows."""
    empty = state.get("empty") or {}
    items = empty.get("items") or []
    if not items:
        return
    total = empty.get("total", len(items))
    emit("EMPTY", f"{total} grid/listbox/tree with no rows {_when(clicked)} -- not a defect by itself; "
                  f"ask whether its message says what to do next")
    shown = items[:EMPTY_PRINT_CAP]
    for item in shown:
        locator = f"{item['tag']}#{item['id']}" if item["id"] else item["tag"]
        message = f'emptyMessage="{item["message"]}"' if item["message"] else "no empty message"
        print(f"  - {locator} | {message}")
    if total > len(shown):
        print(f"  ... and {total - len(shown)} more")


# --- The states this image never reached ---------------------------------------
# HIDDEN: and EMPTY: are facts; whether to act on them was left to a rule in the skill's docs,
# and in a measured comparison writers acted on it in 2 runs of 8 -- one shipped invoice columns
# that were blank once a customer was picked. The preview output is the one thing a writer
# always reads, so the instruction is stated here, where the facts are. Only after a render
# whose controllers ran: an isolated render has no controller to preselect from, and HIDDEN:'s
# own header already points at --click.
NEXT_TARGET_CAP = 3


def _next_targets(state, zul: Path):
    """The few places worth rendering again, one per kind of component, and how many of the
    hidden and empty components were left out. A hidden region is named only when the client can
    open it (a tab's panel) or the .zul gates it on data (`visible="@load(...)"`): one revealed
    by a server event cannot be reached by preselecting anything, and one repeated per row is
    already one of its siblings. Naming all of them buried the two that matter."""
    expressions = _zul_visible_expressions(zul)
    candidates = []
    for item in (state.get("hidden") or {}).get("items") or []:
        reveal = item.get("reveal")
        expression = expressions.get(item["id"]) if item["id"] else None
        if item.get("repeated"):
            continue
        if reveal and reveal.get("locator"):
            label = f' (tab "{reveal["label"]}")' if reveal.get("label") else ""
            candidates.append((item["tag"], f"--click '{reveal['locator']}'{label}"))
        elif expression and _BINDING.match(expression):
            candidates.append((item["tag"], f'{item.get("locator") or item["tag"]} (visible="{expression}")'))
    for item in (state.get("empty") or {}).get("items") or []:
        if not item.get("repeated"):
            locator = f"{item['tag']}#{item['id']}" if item["id"] else item["tag"]
            candidates.append((item["tag"], f"{locator} is empty"))
    kinds, named = set(), []
    for kind, text in candidates:
        if kind not in kinds and len(named) < NEXT_TARGET_CAP:
            kinds.add(kind)
            named.append(text)
    total = sum((state.get(key) or {}).get("total", 0) for key in ("hidden", "empty"))
    return named, total - len(named)


def has_next_state(state, controllers_value, zul: Path) -> bool:
    return controllers_value == "executed" and bool(_next_targets(state, zul)[0])


def emit_next_state(state, controllers_value, zul: Path, live_au=False):
    """Omitted unless controllers executed and at least one hidden or empty component is worth
    naming. On a live render (the launcher answers server events) a click or typing reaches the
    states a handler produces; otherwise those are reached by rendering a variant that preselects them (--replace)."""
    if not has_next_state(state, controllers_value, zul):
        return
    targets, omitted = _next_targets(state, zul)
    left_out = f" {omitted} more hidden or empty component(s) are not named (see HIDDEN: / EMPTY:)." if omitted else ""
    how = (f"--click, --type, --select and --drag what a user would (a button, a filter text, a "
           f"dropdown item, a card dropped on a column, one value the page must reject) -- this "
           f"render is live, so their handlers run"
           if live_au else
           f"--click for a client-side opener; otherwise render a variant that preselects the record "
           f"with the most data: --replace <project file>=<edited copy> --run-controllers (the "
           f"project itself stays untouched) -- and once more with one input the page must reject")
    emit("NEXT", f"this image shows the page before anything is chosen. Not shown yet: "
                 f"{'; '.join(targets)}.{left_out} Render the state that fills them: {how}. "
                 f"See *Rendering the other states* in references/preview-guidelines.md.")
