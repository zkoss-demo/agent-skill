#!/usr/bin/env python3
"""Script-measured dimensions of one writer run, from its stream-json transcript.

    python3 test/cleanroom/ab-metrics.py <sandbox>.out/transcript.jsonl [--list]

Prints JSON: total time, tokens and cost (dimensions 1 and 4), and the errors the
writer ran into while working. Those are a note, not a score: an arm that never
checks its work sees none (decision D16). The error dimension that is compared is
the errors left in the delivery, which the functional scripts record.
--list also prints every counted error, so the counting rule can be checked
against the transcript by hand.

Process error rule: one count per tool call whose result is one of
  - a tool error (is_error), except a Read of a missing file;
  - a Maven build failure (BUILD FAILURE / COMPILATION ERROR);
  - a ZUL parse or render error reported by any command (validate, preview,
    a hand-rolled server): SAXParseException, UiException, PropertyNotFound,
    "Unable to load", ZK error boxes.
Reading the output of a passing validator that lists warnings is not an error.
"""
import json
import re
import sys

ERROR_PATTERNS = [
    ("maven", re.compile(r"BUILD FAILURE|COMPILATION ERROR")),
    ("zul", re.compile(r"STATUS: render-error|SAXParseException|UiException|PropertyNotFoundException|"
                       r"PropertyNotReadableException|NoSuchMethodException|"
                       r"ClassNotFoundException|org\.zkoss\.[\w.]*Exception")),
]


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


def main(path, show):
    calls, errors, result = {}, [], None
    for line in open(path, encoding="utf-8"):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        for c in msg.get("content") or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use":
                calls[c["id"]] = c
            elif c.get("type") == "tool_result":
                call = calls.get(c.get("tool_use_id"), {})
                out = text_of(c.get("content"))
                kind = None
                if c.get("is_error") and not (call.get("name") == "Read" and "does not exist" in out):
                    kind = "tool-error"
                for name, rx in ERROR_PATTERNS:
                    if rx.search(out):
                        kind = name
                        break
                if kind:
                    cmd = call.get("input", {}).get("command") or call.get("input", {}).get("file_path") or ""
                    errors.append({"kind": kind, "tool": call.get("name"), "input": cmd[:160],
                                   "output": out.strip()[:300]})
        if ev.get("type") == "result":
            result = ev
    usage = (result or {}).get("usage", {})
    print(json.dumps({
        "finished": result is not None,
        "terminal_reason": (result or {}).get("terminal_reason"),
        "duration_min": round((result or {}).get("duration_ms", 0) / 60000, 1),
        "num_turns": (result or {}).get("num_turns"),
        "tokens": {k: usage.get(k) for k in ("input_tokens", "output_tokens",
                                             "cache_read_input_tokens", "cache_creation_input_tokens")},
        "cost_usd": (result or {}).get("total_cost_usd"),
        "errors_seen_while_writing": len(errors),
        "errors_seen_while_writing_by_kind": {k: sum(e["kind"] == k for e in errors)
                                   for k in sorted({e["kind"] for e in errors})},
    }, indent=2))
    if show:
        for e in errors:
            print(json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], "--list" in sys.argv)
