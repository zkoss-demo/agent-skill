"""The actions a caller asks for before the capture (--click, --type, --select, --drag), in
command-line order."""

import argparse
import re
from decimal import Decimal
from typing import NamedTuple, Optional

from .locate import TEXT_PREFIX


class PreviewStep(NamedTuple):
    action: str                   # "click", "type", "select" or "drag"
    selector: str                 # what is clicked, typed into, chosen from, or picked up
    text: Optional[str] = None    # "type": the text; "select": the item label
    target: Optional[str] = None  # "drag": the locator the source is dropped on


DRAG_SEPARATOR = "=>"


def click_step(selector: str) -> PreviewStep:
    return PreviewStep("click", selector)


def type_step(spec: str) -> PreviewStep:
    """`<selector>=<text>`, split at the first '=' that is outside [...] and quotes, so an
    attribute selector (`input[name=q]`) keeps its '=' and the text may contain any. The '=' of a
    `text=` selector belongs to the selector: `text=Name=Ada` types "Ada" into the field of the
    label "Name"."""
    return PreviewStep("type", *_split(spec, "=", "<css-selector>=<text>", skip=_selector_prefix(spec)))


def select_step(spec: str) -> PreviewStep:
    """`<selector>=<item label>`, split like a --type spec."""
    return PreviewStep("select", *_split(spec, "=", "<css-selector>=<item label>",
                                         skip=_selector_prefix(spec)))


def drag_step(spec: str) -> PreviewStep:
    """`<source>=><target>`, split at the first '=>' outside [...] and quotes. A selector
    cannot hold '=>' there: '=' only follows an attribute name, '>' is a combinator."""
    expected = "<source selector>=><target selector>"
    source, target = _split(spec, DRAG_SEPARATOR, expected)
    if not target.strip():
        raise argparse.ArgumentTypeError(f"expected {expected}, got {spec!r}")
    return PreviewStep("drag", source, target=target.strip())


def _selector_prefix(spec):
    """How many leading characters of a --type / --select spec are the `text=` selector prefix,
    whose '=' is not the separator."""
    return len(TEXT_PREFIX) if spec.startswith(TEXT_PREFIX) else 0


def _split(spec, separator, expected, skip=0):
    """(left, right) at the first `separator` outside [...] and quotes, looking from index `skip`.
    The left side must not be empty; the right may be, since a --type may clear a field."""
    depth, quote = 0, None
    for index, char in enumerate(spec):
        if index < skip:
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "\"'":
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
        elif depth == 0 and spec.startswith(separator, index):
            left, right = spec[:index].strip(), spec[index + len(separator):]
            if not left:
                break
            return left, right
    raise argparse.ArgumentTypeError(f"expected {expected}, got {spec!r}")


_NUMBER = re.compile(r"[+-]?\d[\d,]*(\.\d+)?|[+-]?\.\d+")


def _as_number(text):
    """The number a field's text spells, with thousands separators, or None."""
    text = text.strip()
    return Decimal(text.replace(",", "")) if _NUMBER.fullmatch(text) else None


def represents(typed, read_back):
    """Whether what a field reads after the round trip is what was typed: the same text once
    trimmed, or -- when both are numbers -- the same number, so `100` read back as `100.00` or
    `1000` as `1,000.00` is the page formatting the value, not discarding it."""
    typed, read_back = typed.strip(), read_back.strip()
    if typed == read_back:
        return True
    typed_number, read_number = _as_number(typed), _as_number(read_back)
    return typed_number is not None and typed_number == read_number
