"""The actions a caller asks for before the capture (--click, --type), in command-line order."""

import argparse
import re
from decimal import Decimal
from typing import NamedTuple, Optional


class PreviewStep(NamedTuple):
    action: str                 # "click" or "type"
    selector: str
    text: Optional[str] = None  # only a "type" step has text


def click_step(selector: str) -> PreviewStep:
    return PreviewStep("click", selector)


def type_step(spec: str) -> PreviewStep:
    """`<selector>=<text>`, split at the first '=' that is outside [...] and quotes, so an
    attribute selector (`input[name=q]`) keeps its '=' and the text may contain any."""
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
        elif char == "=" and depth == 0:
            selector, text = spec[:index].strip(), spec[index + 1:]
            if not selector:
                break
            return PreviewStep("type", selector, text)
    raise argparse.ArgumentTypeError(f"expected <css-selector>=<text>, got {spec!r}")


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
