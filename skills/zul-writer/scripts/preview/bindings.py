"""BINDINGS: ask the launcher to check every binding annotation on the page (?bindings=json)."""

import json
import urllib.error
import urllib.request

from .emit import emit
from .common import debug


# --- The binding check (?bindings=json) -----------------------------------
# The launcher reads the whole page with ZK's own parser -- templates and branches the first
# paint never builds included -- and compiles every annotation the way the binder would. No
# render happens and no Composer or ViewModel runs, so it is asked on every preview: a writer
# who has to remember a flag does not pass it (tasks/zul-writer-ab-runlog.md §9).
#
# Support is told from the answer, not from the launcher's version: a launcher without the
# endpoint ignores the query and serves the page as HTML.

SCOPE = ("checked the whole page, templates included; it does not check that vm properties "
         "or commands exist, nor <include>d pages")


def fetch_bindings(port, request_path, timeout):
    """(answer, None) or (None, why it was not answered). No proxy, as for --listeners."""
    url = f"http://127.0.0.1:{port}{request_path}?bindings=json"
    debug("GET", url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            kind = response.headers.get("Content-Type") or ""
    except urllib.error.HTTPError as failure:
        if failure.code == 500:
            return {"error": _error_message(failure)}, None
        return None, f"the launcher answered HTTP {failure.code}"
    except OSError as failure:
        return None, f"{type(failure).__name__}: {failure}"
    if "json" not in kind:
        return None, "cannot check bindings"
    try:
        answer = json.loads(body)
    except ValueError:
        return None, "cannot check bindings"
    if not isinstance(answer, dict) or "schemaVersion" not in answer:
        return None, "cannot check bindings"
    return answer, None


def _error_message(failure):
    """The structured error body of a page ZK could not parse, reduced to its message."""
    try:
        body = json.loads(failure.read().decode("utf-8", "replace"))
    except (OSError, ValueError):
        return "ZK could not parse the page"
    error = body.get("error") if isinstance(body.get("error"), dict) else body
    return (error.get("message") or error.get("rootCause") or "ZK could not parse the page")


def check_bindings(port, request_path, jar, timeout):
    """The report's `bindings` value: {"mvvm", "problems"}, {"error"} or {"skipped"}."""
    answer, why = fetch_bindings(port, request_path, timeout)
    if why:
        if why == "cannot check bindings":
            why = f"launcher {jar.version} ({jar.source}) cannot check bindings"
        return {"skipped": why}
    if "error" in answer:
        return {"error": answer["error"]}
    return {"mvvm": bool(answer.get("mvvm")), "problems": answer.get("problems") or []}


# Keyed by the launcher's problem kind; the text is what to change.
PROBLEM_FIXES = {
    "expressionSyntax": "correct the expression; a \\' left by a scripted edit is the usual cause",
    "missingValue": "wrap a += concatenation in its own parentheses, write comparisons with ne, ge, "
                    "le, eq, or compute the value in the ViewModel",
    "misplacedAnnotation": "move it to an event attribute (onSelect, onChange)",
}


def _problem_text(problem):
    line = f"line {problem['line']} " if problem.get("line") else ""
    where = f"<{problem.get('tag')}> {problem.get('attribute')}=@{problem.get('annotation')}"
    mark = "  [in template]" if problem.get("inTemplate") else ""
    fix = PROBLEM_FIXES.get(problem.get("kind"))
    return f"{line}{where}: {problem.get('message')}{mark}" + (f" — fix: {fix}" if fix else "")


def emit_bindings(bindings):
    """Omitted only when nothing was asked (an error page). Otherwise always printed, so a
    clean page reads "0 problems" and a launcher too old to ask says so."""
    if not bindings:
        return
    if "skipped" in bindings:
        emit("BINDINGS", f"skipped — {bindings['skipped']}")
        return
    if "error" in bindings:
        emit("BINDINGS", f"could not check — ZK could not parse the page: {bindings['error']}")
        return
    if not bindings["mvvm"]:
        emit("BINDINGS", "no MVVM annotations — nothing to check")
        return
    problems = bindings["problems"]
    noun = "problem" if len(problems) == 1 else "problems"
    emit("BINDINGS", f"{len(problems)} {noun} ({SCOPE})")
    for problem in problems:
        print(f"  ! {_problem_text(problem)}")
    if problems:
        print("  Each line is ZK's own verdict on the markup: fix it before judging the image.")
