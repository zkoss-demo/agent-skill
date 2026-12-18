"""The actions a caller asks for before the capture (--click, --type), in command-line order."""

import argparse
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
