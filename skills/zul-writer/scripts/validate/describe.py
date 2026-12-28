"""--describe: ask the bundled schema about a component."""

import difflib
import textwrap
from pathlib import Path

from .attributes import PASS_THROUGH_ATTRIBUTE_ELEMENTS, build_attribute_map
from .version import (NEW_IN_ZK10_ATTRIBUTES, REMOVED_ATTRIBUTES, REMOVED_COMPONENTS,
                      added_in_zk11_message, components_added_in_zk11, required_edition)
from .xml_layers import collect_element_names


def describe_component(component: str, attrs_asked: list[str], xsd_path: Path, major: int) -> bool:
    """
    Answer, from the bundled schema, what a component is and what it accepts --
    BEFORE the component gets written, rather than after.

    The skill has shipped this 183 KB schema all along and used it only as a
    checker. A checker answers once the markup is already wrong, at the cost of a
    render round; the same file asked first answers for free, exactly, locally,
    with no retrieval involved. Two of six evaluation runs invented this move on
    their own (one learned <charts> takes className/zclass and not sclass, the
    other that <togglebutton> does not exist in ZK 10) and both reported that the
    schema, not the documentation, is what saved them.

    Returns True when the component exists at this ZK version and every asked-for
    attribute is accepted, so the exit code is usable in a script.
    """
    names = collect_element_names(xsd_path)
    if names is None:
        print("lxml is required for --describe. Install with: pip install lxml")
        return False

    element_attrs, attr_elements, wildcard_elements = build_attribute_map(xsd_path)
    if element_attrs is None:
        print("lxml is required for --describe. Install with: pip install lxml")
        return False

    asked = component.lstrip('<').rstrip('>').strip()
    # The schema is case-sensitive, but an agent reaching for a component may not be.
    actual = asked if asked in names else next((n for n in names if n.lower() == asked.lower()), None)

    # Removal is checked BEFORE absence, because the two look identical in this file and
    # mean opposite things. The bundled schema is a single 10.x document, so a component
    # dropped in 10.x is simply missing from it -- and reporting that as "not a ZUL
    # component" would be flatly wrong for a ZK 9 target, where it is valid.
    removed_in, removed_hint = REMOVED_COMPONENTS.get(asked.lower(), (None, None))
    if removed_in is not None and major >= removed_in:
        print(f"Component <{asked}>: REMOVED as of ZK {removed_in}, so not available for your "
              f"ZK {major} target.")
        print(f"  {removed_hint}")
        return False
    if removed_in is not None and actual is None:
        print(f"Component <{asked}>: existed in ZK {major}, removed in ZK {removed_in}.")
        print(f"  {removed_hint}")
        print(f"  The bundled schema is 10.x and no longer declares it, so this tool cannot list "
              f"its attributes. Verify those against the ZK {major} component reference.")
        return True

    if actual is None and major < 11 and asked.lower() in components_added_in_zk11():
        print(f"Component {added_in_zk11_message(asked, major)}")
        return False

    if actual is None:
        print(f"Component <{asked}>: NOT FOUND in the bundled schema.")
        close = difflib.get_close_matches(asked.lower(), sorted(names), n=5, cutoff=0.6)
        if close:
            print(f"  Closest names in the schema: {', '.join(close)}")
        print("  Nothing in the schema declares this component -- do not write it, and do not "
              "assume an add-on jar would supply it without checking.")
        if major < 10:
            print(f"  Caveat: the bundled schema is 10.x, so it cannot confirm a component that "
                  f"exists only in ZK {major}. Absence here is decisive for ZK 10+ and suggestive, "
                  f"not conclusive, for ZK {major}.")
        return False

    status = f"available in ZK {major}"
    if removed_in is not None:
        status += f" (but removed in ZK {removed_in} -- avoid if the project may upgrade)"
    print(f"Component <{actual}>: {status}")
    edition = required_edition(actual)
    if edition:
        print(f"  Edition: requires ZK {edition.upper()}; the CE does not ship it.")

    valid = element_attrs.get(actual)
    if valid is None:
        print("  The schema declares this component but does not resolve an attribute list for it.")
        print("  Treat the attribute set as unknown: verify against the ZK component reference.")
        return not attrs_asked

    if actual in wildcard_elements:
        # Answering No here would be a confident wrong answer about a feature: these
        # elements hand whatever name they are given to an included page, a template,
        # or the component's attribute map. There is no list to check against.
        why = ("passes any attribute it does not recognise on as an argument"
               if actual in PASS_THROUGH_ATTRIBUTE_ELEMENTS
               else "declares xs:anyAttribute, so the schema itself imposes no list")
        print(f"  <{actual}> accepts ARBITRARY attribute names -- it {why}.")
        for want in attrs_asked:
            print(f"  {want.strip()}: accepted (any name is)")
        print("  Nothing here can be checked for you: a typo in the name is legal markup "
              "and will simply be ignored at runtime, so check the spelling against "
              "whatever reads it.")
        return True

    ok = True
    if attrs_asked:
        # The question that actually costs a round is "does it take THIS attribute",
        # and a 40-name list is the wrong shape for proving an absence.
        for want in attrs_asked:
            want = want.strip()
            if want in valid:
                notes = []
                gone = REMOVED_ATTRIBUTES.get(want)
                if gone and actual.lower() in gone[0]:
                    notes.append(f"REMOVED: {gone[1]}")
                    ok = False
                new10 = NEW_IN_ZK10_ATTRIBUTES.get(want)
                if new10 and actual.lower() in new10[0] and major < 10:
                    notes.append(f"NOT IN ZK {major}: {new10[1]}")
                    ok = False
                suffix = (" -- " + "; ".join(notes)) if notes else ""
                print(f"  {want}: accepted{suffix}")
            else:
                ok = False
                near = difflib.get_close_matches(want, sorted(valid), n=4, cutoff=0.5)
                hint = f" Did you mean: {', '.join(near)}?" if near else ""
                print(f"  {want}: NOT accepted on <{actual}>.{hint}")
                elsewhere = sorted(attr_elements.get(want, []))
                if elsewhere:
                    shown = ', '.join(elsewhere[:8])
                    more = f" (+{len(elsewhere) - 8} more)" if len(elsewhere) > 8 else ""
                    print(f"    '{want}' is valid on: {shown}{more}")
        return ok

    listed = sorted(valid)
    print(f"  Accepts {len(listed)} attributes:")
    for line in textwrap.wrap(', '.join(listed), width=92):
        print(f"    {line}")

    deprecated = sorted(a for a in listed
                        if a in REMOVED_ATTRIBUTES and actual.lower() in REMOVED_ATTRIBUTES[a][0])
    if deprecated:
        print(f"  Declared but REMOVED -- do not use: {', '.join(deprecated)}")
    if major < 10:
        too_new = sorted(a for a in listed
                         if a in NEW_IN_ZK10_ATTRIBUTES and actual.lower() in NEW_IN_ZK10_ATTRIBUTES[a][0])
        if too_new:
            print(f"  Declared but NOT available in ZK {major}: {', '.join(too_new)}")

    print("  An attribute absent from that list is not accepted, however plausible it looks. "
          "Use --attr to ask about one directly.")
    return ok
