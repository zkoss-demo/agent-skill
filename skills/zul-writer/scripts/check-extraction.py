#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Extraction Checker

Answers one question after Pass 2 of a model-driven page (references/model-driven-pages.md):
did the extraction change anything besides moving data? Pass 2 may only

  * turn a literal value into a binding or EL expression   (value="Acme" -> @load(vm.name))
  * drop a literal value the controller now sets            (MVC: the Composer sets it by id)
  * replace literal rows with a model and a template        (rows/listitem/treechildren -> model=)

Everything else -- a class, a flex, a component added or removed, a literal edited into
another literal -- is a change the extraction did not need, and the likeliest cause of a page
that looks different after it. Those are listed, and the exit code is 1.

Save the Pass 1 file before extracting (or take it from git: `git show HEAD:path`), then:

    uv run check-extraction.py <pass1.zul> <pass2.zul>

Output:

    EXTRACTION: clean (2 values bound, 1 literal dropped, 1 literal-row group replaced by a model)

    EXTRACTION: 1 unexpected change
      - window/label[1]: sclass: "title" -> "title big"
"""

import argparse
import difflib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DYNAMIC = re.compile(r'\$\{|@\s*(?:load|bind|init|ref)\s*\(')
# A literal value the controller may now supply instead of the markup.
VALUE_ATTRS = {"value", "label", "checked", "selected", "src", "content", "text", "image",
               "title", "tooltiptext", "placeholder", "open"}
# What a model replaces, per component: the literal-row children before, and what may stand
# in their place after (an empty <treechildren/> satisfies the bundled schema).
LITERAL_ROWS = {"listbox": {"listitem", "listgroup", "listgroupfoot"},
                "grid": {"rows"}, "tree": {"treechildren"},
                "combobox": {"comboitem"}, "chosenbox": set(), "radiogroup": {"radio"}}


def brief(value: str | None) -> str:
    """A value as one quoted line, cut short: a <style> body must not flood the report."""
    if value is None:
        return "(none)"
    text = " ".join(value.split())
    return f'"{text[:57]}..."' if len(text) > 60 else f'"{text}"'


def local(name: str) -> str:
    return name.split('}')[-1]


def children(elem):
    return [c for c in elem if isinstance(c.tag, str)]


class Diff:
    def __init__(self):
        self.unexpected, self.bound, self.dropped, self.replaced = [], 0, 0, 0

    def compare(self, a, b, path: str) -> None:
        if local(a.tag) != local(b.tag):
            self.unexpected.append(f"{path}: <{local(a.tag)}> became <{local(b.tag)}>")
            return
        self.attributes(a, b, path)
        self.text(a, b, path)
        a_kids, b_kids = children(a), children(b)
        if "model" in b.attrib and "model" not in a.attrib and local(a.tag) in LITERAL_ROWS:
            rows = LITERAL_ROWS[local(a.tag)]
            a_kids = [c for c in a_kids if local(c.tag) not in rows]
            b_kids = [c for c in b_kids if local(c.tag) != "template"
                      and not (local(c.tag) in rows and not children(c))]
            self.replaced += 1
        self.child_lists(a_kids, b_kids, path)

    def attributes(self, a, b, path: str) -> None:
        for key in sorted(set(a.attrib) | set(b.attrib)):
            before, after, name = a.attrib.get(key), b.attrib.get(key), local(key)
            if before == after:
                continue
            if after is not None and DYNAMIC.search(after):
                self.bound += before is not None   # a new model= is counted as a replacement
                continue
            if after is None and name in VALUE_ATTRS:
                self.dropped += 1
                continue
            self.unexpected.append(f"{path}: {name}: {brief(before)} -> {brief(after)}")

    def text(self, a, b, path: str) -> None:
        before, after = (a.text or "").strip(), (b.text or "").strip()
        if before == after or DYNAMIC.search(after):
            self.bound += bool(before and after)
            return
        if not after:
            self.dropped += 1
            return
        self.unexpected.append(f'{path}: text {brief(before)} -> {brief(after)}')

    def child_lists(self, a_kids, b_kids, path: str) -> None:
        """Align the two child lists by tag first, so one inserted component is reported as
        one addition rather than shifting every sibling after it."""
        key = lambda e: (local(e.tag), e.attrib.get("id"))
        steps, counts = {}, {}
        for i, kid in enumerate(a_kids):
            tag = local(kid.tag)
            counts[tag] = counts.get(tag, 0) + 1
            ident = kid.attrib.get("id")
            step = f"{tag}#{ident}" if ident else f"{tag}[{counts[tag]}]"
            steps[i] = f"{path}/{step}" if path else step
        where = path or "(root)"
        matcher = difflib.SequenceMatcher(None, [key(k) for k in a_kids], [key(k) for k in b_kids],
                                          autojunk=False)
        for op, a1, a2, b1, b2 in matcher.get_opcodes():
            pairs = list(zip(range(a1, a2), range(b1, b2))) if op in ("equal", "replace") else []
            for i, j in pairs:
                self.compare(a_kids[i], b_kids[j], steps[i])
            for i in range(a1 + len(pairs), a2):
                self.unexpected.append(f"{where}: <{local(a_kids[i].tag)}> removed")
            for j in range(b1 + len(pairs), b2):
                self.unexpected.append(f"{where}: <{local(b_kids[j].tag)}> added")


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="List what a Pass 2 extraction changed besides moving data.")
    parser.add_argument("before", help="the Pass 1 .zul (literal data)")
    parser.add_argument("after", help="the Pass 2 .zul (data moved to the controller)")
    args = parser.parse_args(argv)
    try:
        a = ET.parse(args.before).getroot()
        b = ET.parse(args.after).getroot()
    except (OSError, ET.ParseError) as failure:
        print(f"ERROR: {failure}", file=sys.stderr)
        return 2

    diff = Diff()
    diff.compare(a, b, "")
    moved = ", ".join(part for part in (
        plural(diff.bound, "value") + " bound" if diff.bound else "",
        plural(diff.dropped, "literal") + " dropped" if diff.dropped else "",
        plural(diff.replaced, "literal-row group") + " replaced by a model" if diff.replaced else "",
    ) if part) or "nothing moved"
    if not diff.unexpected:
        print(f"EXTRACTION: clean ({moved})")
        return 0
    print(f"EXTRACTION: {plural(len(diff.unexpected), 'unexpected change')} ({moved})")
    for line in diff.unexpected:
        print(f"  - {line}")
    print("NEXT: undo these, or make them in a separate edit after the extraction render.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
