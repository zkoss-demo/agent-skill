"""The actions a caller asks for before the capture (--click, --type, --select, --drag), in
command-line order."""

import argparse
import re
from decimal import Decimal
from typing import NamedTuple, Optional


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
    attribute selector (`input[name=q]`) keeps its '=' and the text may contain any."""
    return PreviewStep("type", *_split(spec, "=", "<css-selector>=<text>"))


def select_step(spec: str) -> PreviewStep:
    """`<selector>=<item label>`, split like a --type spec."""
    return PreviewStep("select", *_split(spec, "=", "<css-selector>=<item label>"))


def drag_step(spec: str) -> PreviewStep:
    """`<source>=><target>`, split at the first '=>' outside [...] and quotes. A selector
    cannot hold '=>' there: '=' only follows an attribute name, '>' is a combinator."""
    expected = "<source selector>=><target selector>"
    source, target = _split(spec, DRAG_SEPARATOR, expected)
    if not target.strip():
        raise argparse.ArgumentTypeError(f"expected {expected}, got {spec!r}")
    return PreviewStep("drag", source, target=target.strip())


def _split(spec, separator, expected):
    """(left, right) at the first `separator` outside [...] and quotes. The left side must not be
    empty; the right may be, since a --type may clear a field."""
    depth, quote = 0, None
    for index, char in enumerate(spec):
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
