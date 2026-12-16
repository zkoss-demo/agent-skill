"""Layer 6: runtime semantics."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path


# --- Layer 6: runtime semantics -------------------------------------------
# Markup that is legal by every static measure and still dies when the page is built.

# A literal `selectedIndex` is applied while the component itself is being constructed, and
# what that means differs per component. The whole table was measured by rendering one page
# per case on BOTH ZK 9.6.6 and ZK 10.3.0.1, with identical results on the two -- so this
# layer needs no version gate:
#
#   component    literal items   bound model      index -1   index >= 0
#   combobox     2 <comboitem>   @load(list)      renders    throws BOTH ways
#   listbox      2 <listitem>    @load(list)      renders    throws BOTH ways
#   radiogroup   2 <radio>       (no model form)  renders    throws
#   tabbox       2 <tab>         (no model form)  THROWS     throws
#   selectbox    (no literal form)  @load(list)   renders    RENDERS, model or not
#   cardlayout   2 child <div>   (no model form)  THROWS     renders inside 0..cards-1
#
# Exceptions raised: `Out of bound: N while size=0` (combobox, listbox), `N out of 0..-1`
# (radiogroup), `No tab at all` (tabbox), `Out of bound: N while size=<cards>` (cardlayout).
# cardlayout was measured on ZK 10 only: it is a zkmax component and ZK 9 CE has none.
#
# Three different timings hide in that table, and picking the wrong one costs a render.
INDEX_ADVICE = {
    # component -> how to express the intended selection instead
    "combobox": 'set value="..." on a readonly combobox, or select from the controller '
                'once the model is in place',
    "listbox": 'mark the item with <listitem selected="true">, or select through the '
               'model (model.addToSelection(...)) after setModel',
    "radiogroup": 'mark the option with <radio selected="true">',
    "tabbox": 'mark the tab with <tab selected="true">',
    "cardlayout": 'leave it on the first card, or switch cards from the controller',
}

# 1. The index is applied BEFORE the literal children are attached and BEFORE any model is
#    set, so every index >= 0 throws whatever the markup says. Counting the children is the
#    wrong model of the timing: an earlier version of this layer stayed silent on
#    `<combobox selectedIndex="0">` with three comboitems right there, because it counted
#    them, and the page it passed died at render.
INDEX_APPLIED_BEFORE_CHILDREN = {"combobox", "listbox", "radiogroup", "tabbox"}

# 2. Two of them reject the "nothing selected" value as well, for opposite reasons, so -1 is
#    not the universal escape hatch it reads as.
NO_UNSELECTED_STATE = {
    "tabbox": 'its setter reaches for a <tabs> child that does not exist yet, so every '
              'literal value dies with "No tab at all"',
    "cardlayout": 'it bounds-checks against the cards it already has, so -1 dies with '
                  '"Out of bound: -1"',
}

# 3. cardlayout is the one component whose children ARE attached first (its exception counts
#    them: `size=2`), so for it the card count is the real bound and the counting rule holds.
#
# selectbox is deliberately in none of these: every literal value measured rendered, with a
# model and without one, on both versions. This layer used to report a bare
# `<selectbox selectedIndex="0"/>` as a certain throw, which was a false positive.


def validate_runtime_semantics(file_path: Path) -> tuple[bool, list[str]]:
    """
    Layer 6: legal markup that throws while the page is being built.

    Currently one rule: a literal selectedIndex on a component that cannot take one yet.
    An evaluation run shipped `<combobox selectedIndex="0">` with no items; it passed all
    five layers and the render died with `Out of bound: 0 while size=0`.

    For combobox, listbox, radiogroup and tabbox this fires unconditionally, because the
    index is applied before the children are attached and before any model is set -- see
    the measured table above. A `model` attribute is NOT an exemption for those four; a
    model-driven `<listbox model="@load(vm.items)" selectedIndex="0">` throws exactly the
    same way.

    `selectedIndex="-1"` is the escape hatch on the first three, but not on tabbox (which
    demands a <tabs> child before any value can be applied) and not on cardlayout (which
    bounds-checks -1 against the cards it already has). cardlayout is also the one component
    here that keeps the counting rule, because its children exist by the time the index
    lands. selectbox is not checked at all: it tolerated every literal value measured.
    """
    errors = []
    try:
        try:
            from lxml import etree
            with open(file_path, 'rb') as f:
                root = etree.parse(f).getroot()
            use_lxml = True
        except ImportError:
            root = ET.parse(file_path).getroot()
            use_lxml = False

        for elem in root.iter():
            if not isinstance(elem.tag, str):
                continue
            tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            tag_l = tag.lower()
            if tag_l not in INDEX_ADVICE:
                continue

            raw = None
            for name, value in elem.attrib.items():
                if (name.split('}')[-1] if '}' in name else name) == 'selectedIndex':
                    raw = value
                    break
            if raw is None:
                continue

            # A bound or computed index is resolved after construction; not ours to judge.
            if not re.fullmatch(r'\s*-?\d+\s*', raw):
                continue
            index = int(raw.strip())
            line_str = f"Line {elem.sourceline}: " if use_lxml and hasattr(elem, 'sourceline') else ""
            advice = INDEX_ADVICE[tag_l]

            if index < 0:
                reason = NO_UNSELECTED_STATE.get(tag_l)
                # On every other component -1 is the documented "nothing selected" value.
                if reason is None:
                    continue
                errors.append(
                    f"{line_str}selectedIndex=\"{index}\" will throw at render time. "
                    f"<{tag}> has no \"nothing selected\" state: {reason}. Drop the attribute "
                    f"instead -- {advice}."
                )
                continue

            # These four throw whatever the markup says: neither the literal items nor a
            # bound model exists yet when the index is applied.
            if tag_l in INDEX_APPLIED_BEFORE_CHILDREN:
                errors.append(
                    f"{line_str}selectedIndex=\"{index}\" will throw at render time. "
                    f"<{tag}> applies the index before its items are attached and before any "
                    f"model is set, so neither literal items nor model=\"...\" makes it safe -- "
                    f"{advice}."
                )
                continue

            # cardlayout, the one component whose children are already attached: the count is
            # the real bound, so an index inside it is genuinely safe.
            cards = sum(1 for c in elem if isinstance(c.tag, str))
            if index < cards:
                continue
            if cards == 0:
                detail = (f"<{tag}> declares no child components, so index {index} has nothing to "
                          f"point at. Add the cards, or drop selectedIndex.")
            else:
                detail = (f"<{tag}> declares {cards} child components, so index {index} is out of "
                          f"range (valid: 0-{cards - 1}).")
            errors.append(
                f"{line_str}selectedIndex=\"{index}\" will throw at render time. {detail}"
            )

        return len(errors) == 0, errors

    except Exception as e:
        return False, [f"Runtime semantics check error: {e}"]
