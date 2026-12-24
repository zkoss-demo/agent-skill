"""The SUMMARY: line and the full text report kept on disk.

Writers pipe the report through `head`, `sed -n`, `grep` and `tail`, and a filter that cuts a
block off reads as "nothing there". The SUMMARY: line sits right after STATUS: so most filters
still show it, and it names every block that has content, so a missing block is noticed. The
whole report is also written beside the PNG, where nothing can filter it."""

import io
import sys
from collections import Counter
from pathlib import Path

from .emit import emit
from .findings import has_next_state

TEXT_REPORT_SUFFIX = ".report.txt"

# Display order of the counted blocks; the line is built from this table so the text and the
# JSON `summary` object cannot disagree.
_COUNTED_BLOCKS = ("bindings", "layout", "hidden", "disabled", "empty", "warnings")


def path_beside(png: Path) -> Path:
    return png.with_name(png.stem + TEXT_REPORT_SUFFIX)


def build_summary(layout, bindings, state, warnings, controllers_value, zul: Path, report_path,
                  variant=False):
    """Counts of every block that has content; blocks without content are left out."""
    findings = layout.get("findings") or []
    counts = {
        "bindings": len((bindings or {}).get("problems") or []),
        "layout": layout.get("total", len(findings)),
        "hidden": (state.get("hidden") or {}).get("total", 0),
        "disabled": (state.get("disabled") or {}).get("total", 0),
        "empty": (state.get("empty") or {}).get("total", 0),
        "warnings": len(warnings),
    }
    summary = {name: count for name, count in counts.items() if count}
    if "layout" in summary:
        summary["layoutRules"] = dict(Counter(f["rule"] for f in findings))
    summary["next"] = has_next_state(state, controllers_value, zul)
    if variant:
        summary["variant"] = True
    summary["fullReport"] = str(report_path)
    return summary


def summary_text(summary):
    parts = []
    for name in _COUNTED_BLOCKS:
        if name not in summary:
            continue
        part = f"{name.upper()} {summary[name]}"
        if name == "layout":
            rules = ", ".join(f"{rule} {n}" for rule, n in summary["layoutRules"].items())
            part += f" ({rules})" if rules else ""
        parts.append(part)
    if summary["next"]:
        parts.append("NEXT yes")
    text = " · ".join(parts) if parts else "nothing to fix measured"
    # First, so a filter that keeps only the head of the line still says whose render it is.
    return f"variant render (see REPLACED) · {text}" if summary.get("variant") else text


def emit_summary(summary):
    emit("SUMMARY", f"{summary_text(summary)} — full report: {summary['fullReport']}")


# --- The copy on disk ------------------------------------------------------

PATH = None            # set once in main(); the exit-2/3 paths run outside it


class _Tee(io.TextIOBase):
    """stdout that also remembers what was written to it."""

    def __init__(self, stream):
        self._stream = stream
        self.written = io.StringIO()

    def write(self, text):
        self.written.write(text)
        return self._stream.write(text)

    def flush(self):
        self._stream.flush()


def start_recording_stdout():
    sys.stdout = _Tee(sys.stdout)


def save_recorded_stdout():
    """The report file equals stdout, byte for byte. Never raises: a copy that cannot be written
    must not change the exit code, and stderr is where a diagnostic goes."""
    recorder = sys.stdout
    sys.stdout = recorder._stream
    if PATH is None:
        return
    try:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        PATH.write_text(recorder.written.getvalue(), encoding="utf-8")
    except OSError as failure:
        print(f"warning: could not write the text report to {PATH}: {failure}",
              file=sys.stderr)
