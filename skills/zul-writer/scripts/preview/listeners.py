"""--listeners: fetch the launcher's listener listing and summarise it."""

import collections
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .capture import _one_line
from .common import debug
from .emit import emit


# --- The listener listing (--listeners) ----------------------------------
# The launcher answers "what runs when this component fires an event?" from the same kind of
# render the screenshot came from (see its README, "Listener listing"). This section only
# fetches that JSON and turns it into the LISTENERS: block; it adds one judgement of its own,
# the command with no handler, because the launcher leaves that to the reader by design.

LISTENERS_PRINT_CAP = 40    # listener rows; problems and undetermined entries are never capped
COMMAND_SOURCES = {"command": "@command", "global-command": "@global-command"}


def fetch_listeners(port, request_path, timeout):
    """(listing, None) or (None, why). A second request to the running launcher, which renders
    the page again in the same mode, so --run-controllers runs the controllers a second time.
    No proxy: the launcher only listens on 127.0.0.1, and an HTTP_PROXY in the environment
    would otherwise receive the request."""
    url = f"http://127.0.0.1:{port}{request_path}?listeners=json"
    debug("GET", url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8")), None
    except urllib.error.HTTPError as failure:
        return None, f"the launcher answered HTTP {failure.code}"
    except (OSError, ValueError) as failure:
        return None, f"{type(failure).__name__}: {failure}"


def _unique_id_lines(zul: Path):
    """id -> line, for every id declared exactly once in the .zul text. The launcher gives a
    component's line only next to a binding annotation (a ZK limit), so an MVC page would have
    no line at all. An id declared twice (two ID spaces) or not at all (it came from an include)
    gets no line rather than a guess; so does every id-less component, because a tree path cannot
    be mapped back to the source once forEach, if, templates and includes have reshaped it."""
    try:
        text = zul.read_text(encoding="utf-8")
    except OSError:
        return {}
    seen = collections.defaultdict(list)
    for match in re.finditer(r"""(?<![\w:.-])id\s*=\s*(["'])([^"'$@{}]+)\1""", text):
        seen[match.group(2)].append(text.count("\n", 0, match.start()) + 1)
    return {ident: lines[0] for ident, lines in seen.items() if len(lines) == 1}


def _listener_text(listener, undetermined=False):
    source, detail = listener.get("source"), listener.get("detail") or ""
    if source == "zscript":
        where = f" (line {listener['line']})" if listener.get("line") else ""
        return f"zscript{where}: {_one_line(detail, 80)}"
    if source == "client":
        return f"client script: {_one_line(detail, 80)}"
    if source == "forward":
        return f"forward to {listener.get('target') or detail}"
    if source == "code":
        return f"listener added in code by {detail}"
    if source == "listen":
        label = f'@Listen("{detail}")'
    elif source in COMMAND_SOURCES:
        label = f"{COMMAND_SOURCES[source]}('{detail}')"
    else:
        label = source or "listener"
    handler = listener.get("handler")
    if not handler:
        # Under an undetermined entry the launcher did not look, which is not "none found".
        return f"{label} → not determined" if undetermined else f"{label} → no handler"
    line = f" (line {listener['handlerLine']})" if listener.get("handlerLine") else ""
    return f"{label} → {handler}{line}"


def summarize_listeners(listing, zul: Path):
    """The listing as rows and problems. Rows that differ only in the indices of their tree
    path collapse into one with a count: under isolation a model-bound grid renders three
    placeholder rows, so a template's button would otherwise be listed -- and, if broken,
    reported -- three times."""
    components = listing.get("components") or []
    undetermined = listing.get("undetermined") or []
    id_lines = _unique_id_lines(zul)
    by_path = {c.get("treePath"): c for c in components}

    def locate(component):
        if component.get("id"):
            name = f"{component.get('tag')}#{component['id']}"
        else:
            name = f"{component.get('tag')} {component.get('treePath')}"
        line = component.get("line") or id_lines.get(component.get("id"))
        return name, line

    def located(component):
        name, line = locate(component)
        return f"{name} line {line}" if line else name

    # An undetermined entry means the launcher could not look, so a missing handler under it
    # is not evidence of anything. No `on` = page-wide.
    blocked = [u.get("on") for u in undetermined]

    def covered(tree_path):
        return any(on is None or tree_path == on or tree_path.startswith(on + "/")
                   for on in blocked)

    groups = collections.OrderedDict()
    for component in components:
        tree_path = component.get("treePath") or ""
        for listener in component.get("listeners") or []:
            key = (component.get("tag"), component.get("id"), component.get("line"),
                   re.sub(r"\[\d+\]", "[]", tree_path), json.dumps(listener, sort_keys=True))
            groups.setdefault(key, []).append(component)

    rows, problems = [], []
    for key, members in groups.items():
        first, listener = members[0], json.loads(key[-1])
        name, line = locate(first)
        unknown = covered(first.get("treePath") or "")
        rows.append({"component": name, "line": line, "event": listener.get("event"),
                     "listener": listener, "count": len(members),
                     "treePaths": [m.get("treePath") for m in members],
                     "text": f"{located(first)} | {listener.get('event')}: "
                             f"{_listener_text(listener, unknown)}"})
        source = listener.get("source")
        if source in COMMAND_SOURCES and not listener.get("handler") and not unknown:
            annotation = "@GlobalCommand" if source == "global-command" else "@Command"
            problems.append({
                "kind": "commandHasNoHandler", "count": len(members),
                "message": f"{COMMAND_SOURCES[source]}('{listener.get('detail')}') on "
                           f"{located(first)} has no {annotation} method in the ViewModel, so "
                           f"{listener.get('event')} does nothing"})

    for warning in listing.get("warnings") or []:
        kind, detail, subject = (warning.get("kind"), warning.get("detail"),
                                 warning.get("subject"))
        if kind == "listenSelectorMatchesNothing":
            message = f'@Listen("{detail}") matches no component, so {subject} never runs'
        elif kind == "forwardTargetNotFound":
            on = located(by_path[subject]) if subject in by_path else subject
            message = f'forward target "{detail}" does not exist (declared on {on})'
        else:
            message = f"{kind}: {detail} ({subject})"
        problems.append({"kind": kind, "count": 1, "message": message})

    return {"controllers": listing.get("controllers"),
            "components": len(components),
            "listeners": sum(row["count"] for row in rows),
            "problems": problems,
            "undetermined": [
                {**u, "text": f"{u.get('reason')}: {u.get('detail')} — on "
                              f"{located(by_path[u['on']]) if u.get('on') in by_path else (u.get('on') or 'the whole page')}"}
                for u in undetermined],
            "rows": rows}


def emit_listeners(listeners):
    """Omitted when --listeners was not passed. Otherwise always printed, even with nothing to
    list: "0 listeners" answers the question, silence does not."""
    if not listeners:
        return
    if listeners.get("skipped"):
        emit("LISTENERS", f"skipped — {listeners['skipped']}")
        return
    problems, undetermined, rows = (listeners["problems"], listeners["undetermined"],
                                    listeners["rows"])
    def count(n, noun):
        return f"{n} {noun}{'' if n == 1 else 's'}"
    emit("LISTENERS", f"{count(listeners['listeners'], 'listener')} on "
                      f"{count(listeners['components'], 'component')}, "
                      f"{count(len(problems), 'problem')}, {len(undetermined)} undetermined")
    for problem in problems:
        times = f"  (×{problem['count']})" if problem["count"] > 1 else ""
        print(f"  ! {problem['message']}{times}")
    for entry in undetermined:
        print(f"  ? {entry['text']}")
    for row in rows[:LISTENERS_PRINT_CAP]:
        times = (f"  (×{row['count']}, same listener on {row['count']} components)"
                 if row["count"] > 1 else "")
        print(f"  - {row['text']}{times}")
    if len(rows) > LISTENERS_PRINT_CAP:
        print(f"  ... and {len(rows) - LISTENERS_PRINT_CAP} more")
