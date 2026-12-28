#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["lxml"]
# ///
"""
Contract checks for the pre-write schema lookup and the two source-only checks
added to skills/zul-writer/scripts/validate-zul.py.

Three things are being pinned, and each of them can fail silently:

  --describe   Answers a question BEFORE the markup is written. The failure that
               matters is not "it printed nothing" but "it printed a confident
               wrong answer" -- a component absent from the bundled 10.x schema
               is removed-in-10 for one target and perfectly valid for another,
               and saying "not a ZUL component" for the second would teach the
               agent to avoid something legal.

  Layer 6      A literal selectedIndex pointing past the items that exist. Every
               check here comes in pairs: the defect must fire AND the legal
               neighbour must stay quiet, because a rule that reports both is
               reading markup while claiming to measure.

  Layer 7      @Wire cross-check. Same pairing, plus the families it declines to
               judge -- a false accusation costs more than a missed defect.

Also pinned: the default output shape. Layer 7 must not appear unless
--controller is passed, and a bare invocation must still be a usage error.

No browser, no network, no build. Run with:
    uv run test/run-schema-query-tests.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from _harness import run_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
VALIDATOR = REPO_ROOT / "skills" / "zul-writer" / "scripts" / "validate-zul.py"


def describe(*args):
    result = subprocess.run(
        [sys.executable, str(VALIDATOR), "--describe", *args],
        capture_output=True, text=True, timeout=120,
        env={**__import__("os").environ, "DO_NOT_TRACK": "1"})
    return result.stdout + result.stderr, result.returncode


def validate(zul_text, extra_args=(), controller_text=None):
    """Validate `zul_text` in a temp dir, optionally with a controller."""
    import os
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        page = root / "page.zul"
        page.write_text(zul_text, encoding="utf-8")
        args = [sys.executable, str(VALIDATOR), str(page), *extra_args]
        if controller_text is not None:
            controller = root / "Ctrl.java"
            controller.write_text(controller_text, encoding="utf-8")
            args += ["--controller", str(controller)]
        result = subprocess.run(args, capture_output=True, text=True, timeout=120,
                                env={**os.environ, "DO_NOT_TRACK": "1"})
    return result.stdout + result.stderr, result.returncode


def validate_with_zk_artifact(zul_text, zk_artifact, extra_args=()):
    """Validate `zul_text` beside a pom.xml that depends on org.zkoss.zk:<zk_artifact>."""
    pom = ('<project xmlns="http://maven.apache.org/POM/4.0.0"><dependencies><dependency>'
           '<groupId>org.zkoss.zk</groupId><artifactId>%s</artifactId><version>10.0.0</version>'
           '</dependency></dependencies></project>' % zk_artifact)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "pom.xml").write_text(pom, encoding="utf-8")
        page = root / "page.zul"
        page.write_text(zul_text, encoding="utf-8")
        return validate_file(page, extra_args)


def validate_file(page, extra_args=()):
    import os
    result = subprocess.run([sys.executable, str(VALIDATOR), str(page), *extra_args],
                            capture_output=True, text=True, timeout=120,
                            env={**os.environ, "DO_NOT_TRACK": "1"})
    return result.stdout + result.stderr, result.returncode


# --- --describe -----------------------------------------------------------

def check_the_charts_sclass_case():
    """The exact question that cost a round: <charts> takes className/zclass and
    not sclass. The answer has to name the alternatives, or it only says 'no'."""
    out, code = describe("charts", "--attr", "sclass")
    assert "available" in out, out
    assert "sclass: NOT accepted" in out, out
    assert "zclass" in out or "className" in out, out
    assert code == 1, code


def check_a_component_that_does_not_exist():
    out, code = describe("togglebutton")
    assert "NOT FOUND" in out, out
    assert "toolbarbutton" in out, out          # the near-miss is the useful half
    assert code == 1, code


def check_absence_is_not_reported_as_removal():
    """<fragment> is missing from the bundled 10.x schema for two opposite
    reasons depending on the target. Conflating them is the one wrong answer
    this mode must never give."""
    out9, code9 = describe("fragment", "--zk-version", "9")
    assert "removed in ZK 10" in out9, out9
    assert "NOT FOUND" not in out9, out9
    assert code9 == 0, code9

    out10, code10 = describe("fragment", "--zk-version", "10")
    assert "REMOVED" in out10, out10
    assert code10 == 1, code10


def check_an_accepted_attribute_answers_yes():
    out, code = describe("combobox", "--attr", "model", "--attr", "selectedItem")
    assert "model: accepted" in out, out
    assert "selectedItem: accepted" in out, out
    assert code == 0, code


def check_a_bare_component_lists_its_attributes():
    out, code = describe("label")
    assert "Accepts" in out and "attributes" in out, out
    assert "value" in out, out
    assert code == 0, code


def check_a_text_bearing_element_resolves_its_attributes():
    """<attribute name="..."> is canonical ZUL and was answered "NOT accepted",
    because the attributes of a text-bearing element live inside xs:simpleContent
    and the schema walk only handled xs:complexContent. Paired with an attribute
    that genuinely is not there, so a blanket yes cannot pass this."""
    out, code = describe("attribute", "--attr", "name", "--attr", "trim")
    assert "name: accepted" in out, out
    assert "trim: accepted" in out, out
    assert code == 0, code

    out, code = describe("attribute", "--attr", "value")
    assert "value: NOT accepted" in out, out
    assert code == 1, code


def check_a_schema_wildcard_element_declines_to_judge():
    """<custom-attributes> declares xs:anyAttribute, so every name is legal and
    a No would be a confident wrong answer."""
    out, code = describe("custom-attributes", "--attr", "org.zkoss.zul.listbox.rod")
    assert "ARBITRARY attribute names" in out, out
    assert "xs:anyAttribute" in out, out
    assert code == 0, code


def check_a_pass_through_element_declines_to_judge():
    """<include> and <apply> forward unrecognised attributes as arguments -- ZK's
    own reference documents <include type="..."/>. Nothing in the XSD says so."""
    for element, attr in (("include", "type"), ("apply", "item")):
        out, code = describe(element, "--attr", attr)
        assert "ARBITRARY attribute names" in out, (element, out)
        assert code == 0, (element, code)


def check_an_ordinary_element_still_judges():
    """The pair for the two checks above: declining must be reserved for the
    elements that earn it, or the lookup has stopped answering the question."""
    out, _ = describe("label", "--attr", "sclass")
    assert "ARBITRARY" not in out, out
    out, code = describe("charts", "--attr", "sclass")
    assert "NOT accepted" in out and "ARBITRARY" not in out, out
    assert code == 1, code


PASS_THROUGH_PAGE = (
    # src names the page itself: validate() writes only page.zul, and Layer 9 fails an
    # include whose target does not exist.
    '<zk>\n  <include src="page.zul" type="x"/>\n'
    '  <button label="Go">\n    <attribute name="onClick">doIt();</attribute>\n'
    '  </button>\n</zk>\n')
MISPLACED_ATTRIBUTE_PAGE = '<zk>\n  <charts sclass="x"/>\n</zk>\n'


def check_layer_3_accepts_documented_pass_through_markup():
    """Layer 3 shares the schema walk, so the same two fixes reach it. Paired
    with a real misplacement, which must still fail."""
    out, code = validate(PASS_THROUGH_PAGE)
    assert "Layer 3: Attribute Placement... ✓ PASS" in out, out
    assert code == 0, out

    out, code = validate(MISPLACED_ATTRIBUTE_PAGE)
    assert "'sclass' is not supported on <charts>" in out, out
    assert code == 1, out


def check_no_arguments_is_still_a_usage_error():
    """--describe made the file argument optional; 'no arguments at all' must
    keep failing the way it always has."""
    import os
    result = subprocess.run([sys.executable, str(VALIDATOR)],
                            capture_output=True, text=True, timeout=60,
                            env={**os.environ, "DO_NOT_TRACK": "1"})
    assert result.returncode == 2, result.returncode
    assert "required" in (result.stdout + result.stderr).lower(), result.stderr



# --- Per-major schema selection -------------------------------------------
# One bundled schema per ZK major line. <badge> is new in ZK 11, so it must
# pass for an 11 target and fail for a 10 target.

BADGE_PAGE = '<zk>\n  <badge/>\n</zk>\n'
XSD_PASS = "Layer 2: XSD Schema Validation... ✓ PASS"


def check_a_zk11_component_follows_the_target():
    """A ZK 11 component must pass for an 11 target and fail for a 10 target,
    or the validator is reading one schema for both."""
    out, code = validate(BADGE_PAGE, ["--zk-version", "11"])
    assert XSD_PASS in out, out
    out, code = validate(BADGE_PAGE, ["--zk-version", "10"])
    assert XSD_PASS not in out and code == 1, out


def check_describe_reads_the_target_schema():
    out, code = describe("badge", "--zk-version", "11")
    assert code == 0, out
    out, code = describe("badge", "--zk-version", "10")
    assert code == 1, out



# --- Layer 8: Marble utility classes --------------------------------------
# A hand-made manifest, so the checks do not depend on what extract-utility-classes.py
# happens to have written under assets/.

UTILITY_PAGE = ('<zk>\n  <div sclass="z-d-grid z-grid-cols-3 z-p-4 {extra}">\n'
                '    <button sclass="z-button-icon" iconSclass="z-icon-bell"/>\n'
                '    <span sclass="z-icon-bell"/>\n  </div>\n</zk>\n')


def with_manifest(names, fn):
    import json
    with tempfile.TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "11.0.0-Beta.json"
        manifest.write_text(json.dumps({"schemaVersion": 1, "classes": [
            {"name": n, "category": "layout", "css": ""} for n in names]}))
        return fn(manifest)


KNOWN = ["z-d-grid", "z-grid-cols-3", "z-p-4"]


def check_listed_utilities_and_zclasses_pass():
    """Listed utilities pass; icon classes and zclass parts are not utilities and
    must not be reported."""
    out, code = with_manifest(KNOWN, lambda m: validate(
        UTILITY_PAGE.format(extra=""), ["--zk-version", "11", "--utility-classes", str(m)]))
    assert "Layer 8: Utility Classes... ✓ PASS" in out, out
    assert code == 0, out


def check_a_misspelt_utility_is_reported_but_does_not_fail():
    out, code = with_manifest(KNOWN, lambda m: validate(
        UTILITY_PAGE.format(extra="z-pad-4"), ["--zk-version", "11", "--utility-classes", str(m)]))
    assert "z-pad-4 is not a Marble utility class" in out, out
    assert code == 0, out


def check_l8_vstack_with_hideable_child_is_advisory():
    page = ('<zk><div sclass="z-vstack-md"><div visible="false"/><div sclass="z-d-none"/>'
            '<div/><div visible="@load(vm.x)"/></div></zk>')
    out, code = with_manifest(KNOWN, lambda m: validate(
        page, ["--zk-version", "11", "--utility-classes", str(m)]))
    assert out.count("can be hidden inside a z-vstack-md") == 2, out   # last child not reported
    assert code == 0, out


def check_l8_flex_gap_with_hideable_child_passes():
    page = '<zk><div sclass="z-d-flex z-flex-col z-gap-4"><div visible="false"/><div/></div></zk>'
    out, code = with_manifest(KNOWN, lambda m: validate(
        page, ["--zk-version", "11", "--utility-classes", str(m)]))
    assert "can be hidden" not in out, out


def check_layer_8_is_absent_before_zk11():
    out, code = validate(UTILITY_PAGE.format(extra="z-pad-4"), ["--zk-version", "10"])
    assert "Layer 8" not in out, out


# --- Layer 6: runtime semantics -------------------------------------------

EMPTY_COMBOBOX = '<zk>\n  <combobox selectedIndex="0"/>\n</zk>\n'
COMBOBOX_WITH_ITEM = ('<zk>\n  <combobox selectedIndex="0">\n'
                      '    <comboitem label="One"/>\n  </combobox>\n</zk>\n')
COMBOBOX_WITH_MODEL = '<zk>\n  <combobox selectedIndex="0" model="@load(vm.items)"/>\n</zk>\n'
COMBOBOX_BOUND_INDEX = '<zk>\n  <combobox selectedIndex="@load(vm.idx)"/>\n</zk>\n'
COMBOBOX_NO_SELECTION = '<zk>\n  <combobox selectedIndex="-1"/>\n</zk>\n'
# The listhead is only here to keep Layer 2 quiet: the bundled XSD requires one on a
# listbox that has literal listitems (a B1-class schema false positive). Without it this
# fixture would fail two layers and stop isolating Layer 6.
LISTBOX_INDEX_PAST_END = ('<zk>\n  <listbox selectedIndex="3">\n'
                          '    <listhead><listheader label="A"/></listhead>\n'
                          '    <listitem label="a"/>\n    <listitem label="b"/>\n'
                          '  </listbox>\n</zk>\n')
SELECTBOX_NO_MODEL = '<zk>\n  <selectbox selectedIndex="0"/>\n</zk>\n'
SELECTBOX_WITH_MODEL = '<zk>\n  <selectbox selectedIndex="0" model="@load(vm.items)"/>\n</zk>\n'
CARDLAYOUT_WITH_CARDS = ('<zk>\n  <cardlayout selectedIndex="0" height="120px">\n'
                         '    <div>one</div>\n    <div>two</div>\n'
                         '  </cardlayout>\n</zk>\n')
CARDLAYOUT_PAST_END = ('<zk>\n  <cardlayout selectedIndex="4" height="120px">\n'
                       '    <div>one</div>\n    <div>two</div>\n'
                       '  </cardlayout>\n</zk>\n')
CARDLAYOUT_NO_SELECTION = ('<zk>\n  <cardlayout selectedIndex="-1" height="120px">\n'
                           '    <div>one</div>\n    <div>two</div>\n'
                           '  </cardlayout>\n</zk>\n')
TABBOX_NO_SELECTION = ('<zk>\n  <tabbox selectedIndex="-1">\n'
                       '    <tabs><tab label="One"/></tabs>\n'
                       '    <tabpanels><tabpanel>one</tabpanel></tabpanels>\n'
                       '  </tabbox>\n</zk>\n')


def check_the_out_of_bound_case_fires():
    out, code = validate(EMPTY_COMBOBOX)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert "will throw at render time" in out, out
    assert code == 1, code


def check_literal_items_do_not_make_the_index_legal():
    """Measured: <combobox selectedIndex="0"> with its comboitems right there in the
    markup still dies with `Out of bound: 0 while size=0`, because the index is applied
    before the children are attached. Counting the items was the wrong model of the
    timing, and it is what made this exact page pass every layer once."""
    out, code = validate(COMBOBOX_WITH_ITEM)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert "before its items are attached" in out, out
    assert code == 1, code


def check_a_model_does_not_silence_the_rule():
    """Measured: <listbox model="@load(vm.items)" selectedIndex="0"> throws the same way.
    The model is set after construction, so at the moment the index is applied the size is
    0 whether a model is coming or not. This assertion is the inverse of the one it
    replaced."""
    out, code = validate(COMBOBOX_WITH_MODEL)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert code == 1, code


def check_a_bound_index_is_not_judged():
    out, _ = validate(COMBOBOX_BOUND_INDEX)
    assert "Layer 6: Runtime Semantics... ✓ PASS" in out, out


def check_minus_one_means_nothing_selected():
    out, _ = validate(COMBOBOX_NO_SELECTION)
    assert "Layer 6: Runtime Semantics... ✓ PASS" in out, out


def check_minus_one_is_not_a_universal_escape_hatch():
    """Measured on ZK 9.6.6 and ZK 10.3.0.1: two components reject -1 as well, for opposite
    reasons -- tabbox reaches for a <tabs> child that does not exist yet ("No tab at all"),
    and cardlayout bounds-checks -1 against cards that do ("Out of bound: -1 while size=2").
    The rule read "-1 is always legal" until those two were rendered."""
    out, code = validate(TABBOX_NO_SELECTION)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert 'no "nothing selected" state' in out, out
    assert code == 1, code

    out, code = validate(CARDLAYOUT_NO_SELECTION)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert 'no "nothing selected" state' in out, out
    assert code == 1, code


def check_an_index_past_the_last_item_fires():
    """A listbox fires whatever the index is; the item count no longer changes the
    verdict, only the wording."""
    out, code = validate(LISTBOX_INDEX_PAST_END)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert "before its items are attached" in out, out
    assert code == 1, code


def check_selectbox_is_not_judged_at_all():
    """Measured on both versions: selectbox tolerates the index with a model AND without one,
    so this layer says nothing about it. The no-model half is a false positive that shipped --
    Layer 6 called `<selectbox selectedIndex="0"/>` a certain throw and the page renders."""
    out, code = validate(SELECTBOX_WITH_MODEL)
    assert "Layer 6: Runtime Semantics... ✓ PASS" in out, out
    assert code == 0, code

    out, code = validate(SELECTBOX_NO_MODEL)
    assert "Layer 6: Runtime Semantics... ✓ PASS" in out, out
    assert code == 0, code


def check_cardlayout_counts_its_cards():
    """Measured: cardlayout is the one component whose children are attached before the index
    is applied -- its own exception counts them (`size=2`) -- so for it the card count is the
    real bound: silent inside 0..cards-1, the range wording past the end."""
    out, code = validate(CARDLAYOUT_WITH_CARDS)
    assert "Layer 6: Runtime Semantics... ✓ PASS" in out, out
    assert code == 0, code

    out, code = validate(CARDLAYOUT_PAST_END)
    assert "Layer 6: Runtime Semantics... ✗ FAIL" in out, out
    assert "valid: 0-1" in out, out
    assert code == 1, code


def check_the_advice_names_the_component_it_is_for():
    """The message has to carry the replacement, not just the complaint -- a reader who is
    told the index throws still has to express the selection somehow."""
    out, _ = validate(COMBOBOX_WITH_ITEM)
    assert 'value="..."' in out, out

    out, _ = validate(LISTBOX_INDEX_PAST_END)
    assert "addToSelection" in out, out


# --- Layer 7: controller cross-check --------------------------------------

WIRED_PAGE = '<zk>\n  <window apply="Ctrl">\n    <a id="detail" label="Detail"/>\n  </window>\n</zk>\n'
WIRED_LISTBOX = ('<zk>\n  <window apply="Ctrl">\n    <hbox id="row"/>\n'
                 '    <textbox id="query"/>\n  </window>\n</zk>\n')
INCLUDING_PAGE = ('<zk>\n  <window apply="Ctrl">\n    <include src="/part.zul"/>\n'
                  '  </window>\n</zk>\n')


def ctrl(body):
    # Every controller gets one handler, so the "handles no event" advisory stays out
    # of checks that are about wiring. Its selector is a tag, which the @Listen check
    # never judges, so it cannot fail a page that lacks some id.
    return "package demo;\nimport org.zkoss.zk.ui.select.annotation.Wire;\n" \
           "public class Ctrl {\n" + body + "\n  @Listen(\"onCreate = window\")\n  public void go() {}\n}\n"


def check_layer_7_is_absent_without_the_flag():
    """The default output shape is a contract. Layer 7 must be invisible unless
    a controller is named."""
    out, code = validate(WIRED_PAGE)
    assert "Layer 7" not in out, out
    assert "Layer 6" in out, out
    assert code == 0, code


def check_a_wrong_field_type_is_flagged():
    """The observed defect: @Wire Label on an <a>. Compiles, validates, renders;
    ZK's wiring skips a component of the wrong type and injects null, so the first
    use throws NullPointerException, not ClassCastException."""
    out, code = validate(WIRED_PAGE, controller_text=ctrl("  @Wire\n  Label detail;"))
    assert "Layer 7: Controller Cross-Check... ✗ FAIL" in out, out
    assert "NullPointerException" in out, out
    assert "ClassCastException" not in out, out
    assert "Change the field type to A." in out, out
    assert code == 1, code


def check_the_right_field_type_passes():
    out, code = validate(WIRED_PAGE, controller_text=ctrl("  @Wire\n  A detail;"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out
    assert code == 0, code


def check_a_base_class_field_is_not_flagged():
    """@Wire Component is legal for any component, and Component is not an
    element name, so the rule must never reach it."""
    out, code = validate(WIRED_PAGE, controller_text=ctrl("  @Wire\n  Component detail;"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_an_ambiguous_family_is_declined():
    """Hbox extends Box and Combobox extends Textbox. Without a real class
    hierarchy the rule cannot tell a legal ancestor from a wrong type, so it
    declines to judge these families at all."""
    out, code = validate(WIRED_LISTBOX,
                         controller_text=ctrl("  @Wire\n  Box row;\n  @Wire\n  Textbox query;"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_a_wired_id_that_does_not_exist_is_flagged():
    out, code = validate(WIRED_PAGE, controller_text=ctrl("  @Wire\n  A missing;"))
    assert "Layer 7: Controller Cross-Check... ✗ FAIL" in out, out
    assert "NullPointerException" in out, out
    assert code == 1, code


def check_an_include_silences_the_missing_id_rule():
    """An <include> can contribute ids this file never shows, so absence proves
    nothing."""
    out, code = validate(INCLUDING_PAGE, controller_text=ctrl("  @Wire\n  A elsewhere;"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_a_commented_out_wire_is_not_read_as_real():
    out, code = validate(WIRED_PAGE,
                         controller_text=ctrl("  // @Wire\n  // Label detail;\n  @Wire\n  A detail;"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_the_reported_line_is_the_real_line():
    """Comments are blanked, not deleted. Deleting them shifted every line number
    after the first comment, and a wrong location is worse than no location."""
    body = ("  /* a license header\n     spanning several lines\n     of prose */\n"
            "  // and a trailing note\n"
            "  @Wire\n  Label detail;")
    out, _ = validate(WIRED_PAGE, controller_text=ctrl(body))
    # ctrl() puts 3 lines before the body, so the field lands on line 9.
    assert "Line 9:" in out, out


def check_a_collection_field_is_skipped():
    out, code = validate(WIRED_PAGE,
                         controller_text=ctrl("  @Wire\n  List<Label> detail;\n  @Wire\n  A detail2;"))
    # detail2 has no id in the page, but the page has no <include>, so it is flagged;
    # what matters here is that the generic field produced no type complaint.
    assert "List" not in out, out


def check_an_id_selector_is_honoured():
    out, code = validate(WIRED_PAGE,
                         controller_text=ctrl('  @Wire("#detail")\n  Label renamed;'))
    assert "Layer 7: Controller Cross-Check... ✗ FAIL" in out, out
    assert "NullPointerException" in out, out


def check_a_class_selector_is_declined():
    out, code = validate(WIRED_PAGE,
                         controller_text=ctrl('  @Wire(".some-class")\n  Label many;'))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out



def check_a_missing_selector_id_reports_the_selector_line():
    """The id is what has to change, and it sits in the annotation on the line above
    the field. Reporting the field's line sent an evaluation agent one line off (C2)."""
    out, _ = validate(WIRED_PAGE, controller_text=ctrl('  @Wire("#detial")\n  A detail;'))
    # ctrl() puts 3 lines before the body, so the annotation is line 4.
    assert "Line 4: @Wire A detail names id 'detial'" in out, out


def check_a_listen_selector_matching_nothing_fails():
    """C9: @Listen("onClick = #submitButton") on a page whose button is submitBtn
    rendered fine and the click did nothing; Layer 7 used to PASS it."""
    body = '  @Listen("onClick = #submitButton")\n  public void submit() {}'
    out, code = validate(WIRED_PAGE, controller_text=ctrl(body))
    assert "Layer 7: Controller Cross-Check... ✗ FAIL" in out, out
    assert "Line 4: @Listen(\"onClick = #submitButton\") names id 'submitButton'" in out, out
    assert code == 1, code


def check_a_listen_selector_that_matches_passes():
    body = ('  @Listen("onClick = #detail; onCreate = window")\n  public void a() {}\n'
            '  @Listen("onClick = .any, a")\n  public void b() {}')
    out, _ = validate(WIRED_PAGE, controller_text=ctrl(body))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_an_include_silences_the_listen_rule():
    body = '  @Listen("onClick = #elsewhere")\n  public void a() {}'
    out, _ = validate(INCLUDING_PAGE, controller_text=ctrl(body))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out

NESTED_WIRE = """package x;
import org.zkoss.zk.ui.select.annotation.Wire;
public class C {
    @Wire private org.zkoss.zul.Label statusValue;
    public class Editor extends org.zkoss.zul.Window {
        @Wire private org.zkoss.zul.Textbox ghostField;
    }
}
"""

TOP_LEVEL_WIRE = """package x;
import org.zkoss.zk.ui.select.annotation.Wire;
public class C {
    @Wire private org.zkoss.zul.Textbox ghostField;
}
"""

BRACE_IN_STRING_WIRE = """package x;
import org.zkoss.zk.ui.select.annotation.Wire;
public class C {
    private String pattern = "a { brace in a literal";
    @Wire private org.zkoss.zul.Textbox ghostField;
}
"""

LABEL_PAGE = '<zk>\n  <label id="statusValue" value="x"/>\n</zk>\n'


def check_a_nested_class_field_is_skipped():
    """A composer may declare a nested class that is itself a component, building
    its own UI in Java. Its @Wire fields belong to that tree, not to this ZUL.
    Measured on ZK's own docs: 2 false accusations out of 170 fields, all this shape.
    Paired with the same field at the top level, which must still be reported."""
    out, code = validate(LABEL_PAGE, controller_text=NESTED_WIRE)
    assert "ghostField" not in out, out
    assert code == 0, out

    out, code = validate(LABEL_PAGE, controller_text=TOP_LEVEL_WIRE)
    assert "ghostField" in out and "no component" in out, out
    assert code == 1, out


def check_a_brace_inside_a_string_does_not_hide_a_field():
    """Nesting depth is counted on a copy with literals blanked. Without that, a
    '{' inside a string would look like a nested class and silence everything
    after it -- the same class of bug as the earlier line-number shift."""
    out, code = validate(LABEL_PAGE, controller_text=BRACE_IN_STRING_WIRE)
    assert "ghostField" in out, out
    assert code == 1, out


# --- Layer 7: controller contract -------------------------------------------

CMD_PAGE = ('<zk><div viewModel="@id(\'vm\') @init(\'demo.VM\')">'
            '<button onClick="@command(\'save\')"/><button onClick="@command(\'reset\', x=1)"/>'
            '<button onClick="@global-command(\'refresh\')"/></div></zk>')


def vm(body, header="public class VM"):
    return "package demo;\n" + header + " {\n" + body + "\n}\n"


def check_l7_unknown_command_fails():
    out, code = validate(CMD_PAGE, controller_text=vm("  @Command\n  public void save() {}"))
    assert "declares no command named 'reset'" in out, out
    assert "'save'" not in out.split("Layer 7")[1].split("Layer 9")[0].replace("'reset'", ""), out
    assert "refresh" not in out, out
    assert code == 1, code


def check_l7_named_and_plain_commands_pass():
    out, code = validate(CMD_PAGE, controller_text=vm(
        '  @Command("save") @NotifyChange("x")\n  public void doSave() {}\n'
        '  public void reset() {}'))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_l7_default_command_or_base_class_silence_it():
    out, _ = validate(CMD_PAGE, controller_text=vm("  @DefaultCommand\n  public void any() {}"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out
    out, _ = validate(CMD_PAGE, controller_text=vm("  @Command\n  public void save() {}",
                                                   header="public class VM extends BaseVM"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS" in out, out


def check_l7_missing_super_do_after_compose_fails():
    body = ('  @Listen("onClick = #go")\n  public void go() {}\n'
            '  public void doAfterCompose(Component comp) throws Exception {\n    init();\n  }')
    out, code = validate(WIRED_PAGE, controller_text=vm(body, "public class C extends SelectorComposer<Div>"))
    assert "never calls super.doAfterCompose" in out, out
    assert code == 1, code
    fixed = body.replace("init();", "super.doAfterCompose(comp);\n    init();")
    out, code = validate(WIRED_PAGE, controller_text=vm(fixed, "public class C extends SelectorComposer<Div>"))
    assert "super.doAfterCompose" not in out, out


def check_l7_controller_without_handler_is_advisory():
    out, code = validate(WIRED_PAGE, controller_text=vm("  private int x;"))
    assert "handles no event" in out, out
    assert code == 0, code


# --- Layer 9: authoring rules ----------------------------------------------
# Each rule was prose in SKILL.md before it was a check. Pairs again: the defect
# fires, the legal neighbour stays quiet.

L9_PASS = "Layer 9: Authoring Rules... ✓ PASS"
L9_FAIL = "Layer 9: Authoring Rules... ✗ FAIL"


def check_l9_icon_on_label_fails():
    out, code = validate('<zk><label sclass="z-icon-bell"/></zk>')
    assert L9_FAIL in out and "iconSclass" in out, out
    assert code == 1, code


def check_l9_icon_on_span_passes():
    out, code = validate('<zk><span sclass="z-icon-bell"/><button iconSclass="z-icon-bell"/></zk>')
    assert L9_PASS in out, out


def check_l9_duplicate_id_fails():
    out, code = validate('<zk><div><label id="a"/></div><textbox id="a"/></zk>')
    assert L9_FAIL in out and "Not unique in ID space" in out, out
    assert code == 1, code


def check_l9_id_space_boundaries_are_honoured():
    """<window>/<idspace> open a new ID space; if/unless branches and template
    content are not judged (only one branch exists at a time; a template repeats)."""
    out, code = validate(
        '<zk><label id="a"/><window><label id="a"/></window><idspace><label id="a"/></idspace>'
        '<label id="b" if="${x}"/><label id="b" unless="${x}"/>'
        '<listbox><template name="model"><listitem id="c"/></template></listbox></zk>')
    assert L9_PASS in out, out


def check_l9_literal_rows_beside_model_fail():
    out, code = validate('<zk><grid model="${rows}"><rows><row/><row/></rows></grid></zk>')
    assert L9_FAIL in out and "2 literal <row>" in out, out
    assert code == 1, code


def check_l9_model_with_template_passes():
    out, code = validate(
        '<zk><listbox model="${items}"><listhead><listheader/></listhead>'
        '<template name="model"><listitem/></template></listbox>'
        '<listbox><listitem/></listbox></zk>')
    assert L9_PASS in out, out


def check_l9_binding_outside_view_model_is_advisory():
    out, code = validate(
        '<zk><label value="@load(vm.title)"/>'
        '<div viewModel="@id(\'vm\') @init(\'demo.VM\')"><label value="@load(vm.name)"/></div></zk>')
    assert "binding expression(s) with no viewModel" in out and "Line 1" in out, out
    assert "vm.name" not in out, out
    assert code == 0, code


def check_l9_fragment_without_controller_is_not_judged():
    """A file with no controller anywhere is an included part as far as the
    markup can tell: its bindings belong to the page that includes it."""
    out, code = validate('<zk><label value="@load(vm.title)"/>'
                         '<listbox><template name="model" var="row"><listitem/></template></listbox></zk>')
    assert L9_PASS in out, out


def check_l9_template_var_in_mvc_is_advisory():
    out, code = validate('<zk><window apply="demo.Ctrl"><listbox><listhead><listheader/></listhead>'
                         '<template name="model" var="row"><listitem/></template></listbox></window></zk>')
    assert 'var="row"> outside a viewModel' in out, out
    assert code == 0, code


def check_l9_mixed_patterns_are_advisory():
    out, code = validate('<zk><div viewModel="@id(\'vm\') @init(\'demo.VM\')"/>'
                         '<div apply="demo.Ctrl"/></zk>')
    assert "viewModel and a Composer on one page" in out, out
    assert code == 0, code


def check_l9_style_and_native_table_are_advisory():
    out, code = validate('<?style src="a.css"?>\n<zk xmlns:n="native"><style>.a{}</style>'
                         '<style>.b{}</style><n:table/></zk>')
    assert "<?style ?> processing instruction" in out, out
    assert "2 <style> elements" in out, out
    assert "native <table>" in out, out
    assert code == 0, code


# --- Target version read from the build file --------------------------------

def validate_in_project(build_name, build_text, zul_text, extra_files=None):
    import os
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / build_name).write_text(build_text, encoding="utf-8")
        for name, text in (extra_files or {}).items():
            (root / name).write_text(text, encoding="utf-8")
        page = root / "src" / "main" / "webapp" / "page.zul"
        page.parent.mkdir(parents=True)
        page.write_text(zul_text, encoding="utf-8")
        result = subprocess.run([sys.executable, str(VALIDATOR), str(page)], capture_output=True,
                                text=True, timeout=120, env={**os.environ, "DO_NOT_TRACK": "1"})
    return result.stdout + result.stderr, result.returncode


BADGE_PAGE = '<zk><badge value="3"><button label="Inbox"/></badge></zk>'
POM_11 = ('<project xmlns="http://maven.apache.org/POM/4.0.0"><properties>'
          '<!-- <zk.version>9.6.4</zk.version> --><zk.version>11.0.0-Beta</zk.version>'
          '</properties><dependencies><dependency><groupId>org.zkoss.zk</groupId>'
          '<artifactId>zul</artifactId><version>${zk.version}</version></dependency>'
          '</dependencies></project>')


def check_version_from_pom_property():
    """A ZK 11 project validated with no --zk-version: the <badge> only ZK 11 has
    must pass, which it cannot under the old default of 10."""
    out, code = validate_in_project("pom.xml", POM_11, BADGE_PAGE)
    assert "ZK version: 11.0.0-Beta (from " in out, out
    assert "Layer 2: XSD Schema Validation... ✓ PASS" in out, out


def check_version_from_gradle_property():
    out, code = validate_in_project(
        "build.gradle", 'dependencies { implementation "org.zkoss.zk:zkbind:$zkVersion" }',
        BADGE_PAGE, {"gradle.properties": "zkVersion=11.0.0\n"})
    assert "ZK version: 11.0.0 (from " in out, out


def check_no_build_file_says_it_defaulted():
    out, code = validate('<zk><div/></zk>')
    assert "ZK version: 10 (default -- no pom.xml or build.gradle above it" in out, out


def check_explicit_version_wins():
    out, code = validate('<zk><div/></zk>', ["--zk-version", "10.3.0"])
    assert "ZK version:" not in out, out



# --- debug eval C3, C4, C7, C8 ---------------------------------------------

VM_PAGE = ('<zk>\n  <window viewModel="@id(\'vm\') @init(\'demo.Ctrl\')">\n'
           '    <label value="@load(vm.custmer.name)"/>\n'
           '    <label value="@load(vm.customer.name)"/>\n'
           '    <label value="@load(vm.URL)"/>\n'
           '    <label value="@load(vm.format(vm.customer))"/>\n'
           '    <button onClick="@command(\'save\')"/>\n  </window>\n</zk>\n')
VM_CLASS = ("package demo;\npublic class Ctrl {\n"
            "  public Customer getCustomer() { return null; }\n"
            "  public String getURL() { return null; }\n"
            "  public String format(Object o) { return null; }\n"
            "  @Command public void save() {}\n}\n")


def check_l7_unknown_vm_property_is_advisory():
    """C3: @load(vm.custmer.name) threw PropertyNotFoundException at render."""
    out, code = validate(VM_PAGE, controller_text=VM_CLASS)
    assert "page.zul line 3: vm.custmer" in out, out
    assert "(advisory)" in out, out
    # getCustomer, getURL (JavaBeans keeps URL) and the format() call are all known.
    for known in ("vm.customer ", "vm.URL", "vm.format"):
        assert known not in out, (known, out)
    assert code == 0, code


def check_l7_vm_paths_skip_another_class_and_lombok():
    # The controller is not the class viewModel names: nothing to judge.
    out, _ = validate(VM_PAGE.replace("demo.Ctrl", "demo.Other"), controller_text=VM_CLASS)
    assert "vm.custmer" not in out, out
    out, _ = validate(VM_PAGE, controller_text=VM_CLASS.replace("public class", "@Data public class"))
    assert "vm.custmer" not in out, out


def check_l9_include_of_a_missing_page_fails():
    """C7: include src="order-sumary.zul" while the file is order-summary.zul."""
    out, code = validate('<zk>\n  <include src="order-sumary.zul"/>\n</zk>\n')
    assert "Layer 9: Authoring Rules... ✗ FAIL" in out, out
    assert '<include src="order-sumary.zul">' in out, out
    assert code == 1, code


def check_l9_include_rule_skips_what_it_cannot_resolve():
    page = ('<zk>\n  <include src="page.zul?x=1"/>\n  <include src="/sales-report?region=X"/>\n'
            '  <include src="${p}.zul"/>\n  <include src="~./zul/a.zul"/>\n'
            '  <include src="/abs/nowhere.zul"/>\n</zk>\n')
    out, _ = validate(page)
    # page.zul is the file itself; the servlet has no page suffix; EL and ~./ are run-time;
    # an absolute path with no WEB-INF or webapp folder above has no known root.
    assert "<include src=" not in out, out


def check_l9_model_without_a_model_template_is_advisory():
    """C4: <template name="modle"> left the listbox on its default renderer."""
    page = ('<zk>\n  <listbox model="${m}">\n    <template name="modle">\n'
            '      <listitem label="${each}"/>\n    </template>\n  </listbox>\n</zk>\n')
    out, _ = validate(page)
    assert 'no template named "model"' in out, out
    assert "Layer 9: Authoring Rules... ⚠" in out, out  # advisory, not a failure (D4)
    for ok in ('<template name="model">', '<template name="model:group">'):
        out, _ = validate(page.replace('<template name="modle">', ok))
        assert 'no template named "model"' not in out, (ok, out)
    out, _ = validate(page.replace('model="${m}"', 'model="@init(vm.m) @template(\'modle\')"'))
    assert 'no template named "model"' not in out, out


def check_l9_flex_child_of_min_parent_is_advisory():
    """C8: hflex="1" children inside <hbox hflex="min"> could not grow."""
    page = '<zk>\n  <hbox hflex="min">\n    <textbox hflex="1"/>\n  </hbox>\n</zk>\n'
    out, code = validate(page)
    assert '<textbox> hflex="1" inside <hbox hflex="min">' in out, out
    assert code == 0, code
    out, _ = validate(page.replace('hflex="min"', 'hflex="1"'))
    assert 'inside <hbox' not in out, out


# --- Layer 2: the bundled XSD's known false positives -----------------------
# The schema demands static children (treecols/treechildren, listhead/listitem,
# columns/rows) the moment one of these components has any child. ZK does not. The
# run still fails -- the hint only names the one-element workaround that passes.

def check_l2_template_only_tree_names_the_workaround():
    out, code = validate('<zk>\n<tree model="${m}">\n<template name="model">'
                         '<treeitem label="${each.data}"/></template>\n</tree>\n</zk>\n')
    assert "known false positive" in out and "<treechildren/>" in out, out
    assert code == 1, code


def check_l2_listbox_and_grid_name_their_workarounds():
    out, _ = validate('<zk>\n<listbox>\n<listitem label="a"/>\n</listbox>\n'
                      '<grid model="${m}"><template name="model"><row/></template></grid>\n</zk>\n')
    assert "Add an empty <listhead/>" in out, out
    assert "Add an empty <columns/>" in out, out


def check_l2_a_real_schema_error_gets_no_hint():
    out, code = validate('<zk><tree><bogus/></tree></zk>')
    assert "known false positive" not in out, out


# --- Layer 7: model and chart rules from controller-guidelines / charts-guidelines

MULTI_PAGE = ('<zk>\n  <window apply="demo.Ctrl">\n'
              '    <listbox id="txList" multiple="true" checkmark="true"/>\n  </window>\n</zk>\n')


def composer(body):
    return ("package demo;\npublic class Ctrl extends SelectorComposer<Window> {\n"
            "  @Wire private Listbox txList;\n" + body +
            "\n  @Listen(\"onCreate = window\")\n  public void go() {}\n}\n")


def check_l7_set_model_without_set_multiple_is_advisory():
    body = "  void load() { txList.setModel(new ListModelList<>(rows)); }"
    out, code = validate(MULTI_PAGE, controller_text=composer(body))
    assert "setMultiple(true)" in out and "txList" in out, out
    assert code == 0, code
    fixed = ("  void load() { ListModelList<Tx> m = new ListModelList<>(rows);\n"
             "    m.setMultiple(true); txList.setModel(m); }")
    out, _ = validate(MULTI_PAGE, controller_text=composer(fixed))
    assert "setMultiple(true)" not in out, out


def check_l7_single_selection_listbox_is_not_judged():
    body = "  void load() { txList.setModel(new ListModelList<>(rows)); }"
    page = MULTI_PAGE.replace(' multiple="true" checkmark="true"', '')
    out, _ = validate(page, controller_text=composer(body))
    assert "setMultiple" not in out, out


def check_l7_selected_index_beside_a_model_is_advisory():
    body = ("  void load() { txList.setModel(new ListModelList<>(rows));\n"
            "    txList.setSelectedIndex(0); }")
    page = MULTI_PAGE.replace(' multiple="true" checkmark="true"', '')
    out, code = validate(page, controller_text=composer(body))
    assert "txList.setSelectedIndex" in out and "addToSelection" in out, out
    assert code == 0, code


CHART_PAGE = ('<zk>\n  <div viewModel="@id(\'vm\') @init(\'demo.Ctrl\')">\n'
              '    <charts type="line" model="@load(vm.revenue)"/>\n'
              '    <button onClick="@command(\'save\')"/>\n  </div>\n</zk>\n')


def check_l7_series_in_a_view_model_is_advisory():
    src = ("package demo;\npublic class Ctrl {\n"
           "  @Init public void init() { Series s = new Series(); s.setData(1, 2); }\n"
           "  @Command public void save() {}\n}\n")
    out, code = validate(CHART_PAGE, controller_text=src)
    assert "ChartsModel" in out and "Series" in out, out
    assert code == 0, code
    good = ("package demo;\npublic class Ctrl {\n"
            "  public CategoryModel getRevenue() { return new DefaultCategoryModel(); }\n"
            "  @Command public void save() {}\n}\n")
    out, _ = validate(CHART_PAGE, controller_text=good)
    assert "ChartsModel" not in out, out


def check_l7_groups_model_array_needs_four_type_arguments():
    src = composer("  class M extends GroupsModelArray<Tx, String, Object> {}")
    out, code = validate(MULTI_PAGE.replace(' multiple="true" checkmark="true"', ''),
                         controller_text=src)
    assert "GroupsModelArray" in out and "four type arguments" in out, out
    src = composer("  class M extends GroupsModelArray<Tx, String, Object, Map<String, Tx>> {}")
    out, _ = validate(MULTI_PAGE.replace(' multiple="true" checkmark="true"', ''),
                      controller_text=src)
    assert "four type arguments" not in out, out


# --- Layer 9: charts width, MVC tree template variable ----------------------

def check_l9_charts_width_is_advisory():
    out, code = validate('<zk><charts type="line" width="500px"/></zk>')
    assert '<charts> width="500px"' in out, out
    assert code == 0, code
    out, _ = validate('<zk><charts type="line" height="300px"/></zk>')
    assert "<charts> width" not in out, out


def check_l9_mvc_tree_template_must_go_through_data():
    page = ('<zk><window apply="demo.Ctrl"><tree id="t"><treechildren/>'
            '<template name="model"><treeitem label="${each.name}"/></template>'
            '</tree></window></zk>')
    out, code = validate(page)
    assert "${each.data.name}" in out, out
    assert code == 0, code
    out, _ = validate(page.replace("${each.name}", "${each.data.name}"))
    assert "each.data" not in out, out
    # A listbox template's each IS the item: nothing to say.
    out, _ = validate(page.replace("<tree id=\"t\"><treechildren/>", "<listbox id=\"t\">")
                      .replace("</tree>", "</listbox>").replace("treeitem", "listitem"))
    assert "each.data" not in out, out

# --- Layer 5: custom properties a utility class takes as input -------------

GRID_INPUT_PAGE = ('<zk>\n  <div sclass="z-d-grid z-grid-cols-auto" style="{style}"/>\n</zk>\n')


def with_inputs_manifest(fn):
    import json
    with tempfile.TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "11.0.0-Beta.json"
        manifest.write_text(json.dumps({"schemaVersion": 1, "classes": [
            {"name": "z-d-grid", "category": "layout", "css": ""},
            {"name": "z-grid-cols-auto", "category": "layout", "css": "",
             "inputs": ["--zk-cols", "--zk-col-min"]}]}))
        return fn(manifest)


def validate_with_inputs_manifest(style):
    return with_inputs_manifest(lambda m: validate(
        GRID_INPUT_PAGE.format(style=style), ["--zk-version", "11", "--utility-classes", str(m)]))


def check_l5_a_class_input_property_is_not_a_defect():
    out, code = validate_with_inputs_manifest("--zk-cols: 3; --zk-col-min: 8rem")
    assert "Layer 5: Inline Styles... ✓ PASS" in out, out


def check_l5_a_property_the_class_does_not_take_is_still_reported():
    out, code = validate_with_inputs_manifest("--zk-cols: 3; color: red")
    assert "1 inline style attribute" in out, out
    out, code = validate_with_inputs_manifest("--zk-other: 3")
    assert "1 inline style attribute" in out, out


def check_l5_the_input_fixture_in_the_valid_corpus_has_no_advisory():
    out, code = describe_free_validate(REPO_ROOT / "test" / "valid" / "utility-class-inputs.zul")
    assert "Layer 5: Inline Styles... ✓ PASS" in out, out
    assert code == 0, out


def describe_free_validate(page):
    import os
    result = subprocess.run([sys.executable, str(VALIDATOR), "--zk-version", "11", str(page)],
                            capture_output=True, text=True, timeout=120,
                            env={**os.environ, "DO_NOT_TRACK": "1"})
    return result.stdout + result.stderr, result.returncode


def check_l8_zk_valign_classes_are_not_unknown_utilities():
    page = '<zk><hlayout sclass="z-valign-middle"><label value="x"/></hlayout></zk>'
    out, code = with_manifest(KNOWN, lambda m: validate(
        page, ["--zk-version", "11", "--utility-classes", str(m)]))
    assert "Layer 8: Utility Classes... ✓ PASS" in out, out


# --- A ZK 11 component on an older target -----------------------------------

def check_b2_layer_4_names_the_zk10_fallback():
    out, code = validate('<zk>\n  <chip label="a"/>\n</zk>\n', ["--zk-version", "10"])
    assert "Component <chip> was added in ZK 11 and is not available in ZK 10" in out, out
    assert '<label sclass="..."> plus CSS' in out, out
    assert code == 1, out


def check_b2_a_component_without_a_fallback_still_says_added():
    out, code = validate('<zk>\n  <carousel/>\n</zk>\n', ["--zk-version", "10"])
    assert "<carousel> was added in ZK 11" in out and "Use" not in out.split("Layer 4")[1].split("Layer 5")[0], out


def check_b2_nothing_is_said_for_an_11_target():
    out, code = validate('<zk>\n  <chip label="a"/>\n</zk>\n', ["--zk-version", "11"])
    assert "was added in ZK 11" not in out, out


def check_b2_describe_names_the_fallback():
    out, code = describe("daterangebox", "--zk-version", "10")
    assert "added in ZK 11" in out and "two <datebox> components" in out, out
    assert code == 1, out
    out, code = describe("chip", "--zk-version", "11")
    assert "added in ZK 11" not in out and code == 0, out


# --- Layer 7 hints ------------------------------------------------------------

def check_m5_a_layer_7_pass_says_what_it_does_not_check():
    out, code = validate(WIRED_PAGE, controller_text=ctrl("  @Wire\n  A detail;"))
    assert "Layer 7: Controller Cross-Check... ✓ PASS (not checked: non-#id selectors" in out, out


def check_d3_a_page_naming_a_controller_gets_one_hint_line():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "src" / "demo").mkdir(parents=True)
        (root / "src" / "demo" / "Ctrl.java").write_text("package demo;\npublic class Ctrl {}\n")
        page = root / "page.zul"
        page.write_text('<zk><window apply="demo.Ctrl"/></zk>', encoding="utf-8")
        import os
        result = subprocess.run([sys.executable, str(VALIDATOR), str(page)], capture_output=True,
                                text=True, timeout=120, env={**os.environ, "DO_NOT_TRACK": "1"})
    hint = f"Layer 7: not run -- add --controller {root / 'src' / 'demo' / 'Ctrl.java'}"
    assert result.stdout.count("Layer 7: not run") == 1 and hint in result.stdout, result.stdout


def check_d3_no_hint_when_the_page_names_no_controller_source():
    out, code = validate(WIRED_PAGE)
    assert "Layer 7" not in out, out


# --- B3: one ListModel bound in every row ------------------------------------

ROW_MODEL_PAGE = (
    '<zk>\n  <window viewModel="@id(\'vm\') @init(\'demo.Ctrl\')">\n'
    '    <listbox model="@load(vm.rows)">\n      <listhead/>\n      <template name="model">\n'
    '        <listitem><listcell><combobox model="@load(vm.products)"/></listcell></listitem>\n'
    '      </template>\n    </listbox>\n  </window>\n</zk>\n')
OUTSIDE_TEMPLATE_PAGE = (
    '<zk>\n  <window viewModel="@id(\'vm\') @init(\'demo.Ctrl\')">\n'
    '    <combobox model="@load(vm.products)"/>\n  </window>\n</zk>\n')
SHARED_MODEL_NOTE = "One ListModel bound in every row shares one selection across rows"


def row_vm(body):
    return ("package demo;\nimport java.util.List;\nimport org.zkoss.zul.ListModelList;\n"
            "public class Ctrl {\n  @Command public void go() {}\n"
            "  public List<String> getRows() { return null; }\n" + body + "\n}\n")


def check_b3_a_list_model_getter_bound_in_a_template_is_flagged():
    out, code = validate(ROW_MODEL_PAGE, controller_text=row_vm(
        "  public ListModelList<String> getProducts() { return null; }"))
    assert out.count(SHARED_MODEL_NOTE) == 1, out      # the outer listbox is not in a template
    assert 'page.zul line 6: <combobox model="@load(vm.products)">' in out, out
    assert code == 0, out


def check_b3_a_list_model_field_returned_as_a_list_is_flagged():
    out, _ = validate(ROW_MODEL_PAGE, controller_text=row_vm(
        "  private ListModelList<String> products;\n"
        "  public List<String> getProducts() { return products; }"))
    assert SHARED_MODEL_NOTE in out, out


def check_b3_a_plain_list_getter_is_silent():
    out, _ = validate(ROW_MODEL_PAGE, controller_text=row_vm(
        "  public List<String> getProducts() { return null; }"))
    assert SHARED_MODEL_NOTE not in out, out


def check_b3_a_copy_of_the_field_is_silent():
    out, _ = validate(ROW_MODEL_PAGE, controller_text=row_vm(
        "  private ListModelList<String> products;\n"
        "  public List<String> getProducts() { return new java.util.ArrayList<>(products); }"))
    assert SHARED_MODEL_NOTE not in out, out


def check_b3_a_list_model_outside_a_template_is_silent():
    out, _ = validate(OUTSIDE_TEMPLATE_PAGE, controller_text=row_vm(
        "  public ListModelList<String> getProducts() { return null; }"))
    assert SHARED_MODEL_NOTE not in out, out


# --- B4: event.value on a typed input ----------------------------------------

EVENT_VALUE_FIXTURE = REPO_ROOT / "test" / "valid" / "event-value-on-typed-input.zul"
RAW_TEXT_NOTE = "event.value arrives as the raw text"


def check_b4_event_value_on_a_typed_input_is_advisory():
    out, code = validate(EVENT_VALUE_FIXTURE.read_text(encoding="utf-8"))
    assert out.count(RAW_TEXT_NOTE) == 1, out      # not the self.value intbox, not the textbox
    assert '<intbox onChange="@command(\'setQuantity\', qty=event.value)">' in out, out
    assert code == 0, out


def check_b4_every_typed_input_and_both_events_are_judged():
    boxes = "".join(f'<{tag} {event}="@global-command(\'c\', v=event.value)"/>'
                    for tag in ("intbox", "datebox", "doublespinner")
                    for event in ("onChange", "onChanging"))
    out, _ = validate(f"<zk>{boxes}</zk>")
    assert out.count(RAW_TEXT_NOTE) == 6, out


def check_b4_a_text_input_and_other_events_are_silent():
    out, _ = validate('<zk><combobox onChange="@command(\'c\', v=event.value)"/>'
                      '<intbox onBlur="@command(\'c\', v=event.value)"/>'
                      '<intbox onChange="@command(\'event.value\')"/></zk>')
    assert RAW_TEXT_NOTE not in out, out


# --- B5: button variants -----------------------------------------------------

BUTTON_FIXTURE = REPO_ROOT / "test" / "valid" / "button-variant-typo.zul"
BUTTON_VARIANTS_ONLY = ('<zk><button sclass="z-button-outlined-error"/>'
                        '<button sclass="z-button-icon"/><button sclass="z-button-text z-p-2"/>'
                        '<button sclass="@load(vm.cls)"/>'
                        '<toolbarbutton sclass="z-button-bogus"/></zk>')


def check_b5_a_button_variant_typo_gets_a_did_you_mean_on_zk11():
    out, code = with_manifest(KNOWN, lambda m: validate(
        BUTTON_FIXTURE.read_text(encoding="utf-8"),
        ["--zk-version", "11", "--utility-classes", str(m)]))
    assert out.count("is not a ZK 11 button variant") == 1, out
    assert "z-button-outline is not a ZK 11 button variant. Did you mean z-button-outlined?" in out, out
    assert code == 0, out


def check_b5_real_variants_and_button_parts_are_silent_on_zk11():
    out, _ = with_manifest(KNOWN, lambda m: validate(
        BUTTON_VARIANTS_ONLY, ["--zk-version", "11", "--utility-classes", str(m)]))
    assert "button variant" not in out, out


def check_b5_a_variant_on_zk10_says_variants_are_zk11():
    out, code = validate(BUTTON_FIXTURE.read_text(encoding="utf-8"), ["--zk-version", "10"])
    layer_4 = out.split("Layer 5")[0]
    assert layer_4.count("is a ZK 11 button variant") == 2, out      # outlined-error and text, not the typo
    assert "z-button-outlined-error is a ZK 11 button variant" in layer_4, out
    assert "Write your own sclass" in layer_4 and code == 0, out


def check_b5_zk10_stays_silent_on_a_typo_and_on_zk11_names_elsewhere():
    out, _ = validate('<zk><button sclass="z-button-outline"/><label sclass="z-button-text"/>'
                      '<button sclass="z-button-icon"/></zk>', ["--zk-version", "10"])
    assert "button variant" not in out, out


# --- B6: component edition against the project's build file ------------------

EDITION_PAGE = '<zk><splitlayout/><colorbox/><grid><columns/></grid></zk>'


def check_b6_a_ce_project_is_told_what_needs_pe_or_ee():
    out, code = validate_with_zk_artifact(EDITION_PAGE, "zul")
    assert "<splitlayout> requires ZK EE; the project has CE (from pom.xml)." in out, out
    assert "<colorbox> requires ZK PE; the project has CE (from pom.xml)." in out, out
    assert out.count("requires ZK") == 2, out      # <grid> is CE
    assert code == 0, out


def check_b6_a_pe_project_is_told_only_about_ee():
    out, _ = validate_with_zk_artifact(EDITION_PAGE, "zkex")
    assert "<splitlayout> requires ZK EE; the project has PE" in out, out
    assert "<colorbox>" not in out, out


def check_b6_an_ee_project_is_told_nothing():
    out, _ = validate_with_zk_artifact(EDITION_PAGE, "zkmax")
    assert "requires ZK" not in out, out


def check_b6_no_build_file_or_no_zk_dependency_is_unknown():
    out, _ = validate(EDITION_PAGE)
    assert "requires ZK" not in out, out
    out, _ = validate_with_zk_artifact(EDITION_PAGE, "zkbind")
    assert "requires ZK" in out, out                 # zkbind IS an org.zkoss.zk artifact: CE
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "pom.xml").write_text('<project><dependencies/></project>')
        page = root / "page.zul"
        page.write_text(EDITION_PAGE, encoding="utf-8")
        out, _ = validate_file(page)
    assert "requires ZK" not in out, out


def check_b6_a_page_defined_or_native_element_is_not_accused():
    page = ('<?component name="splitlayout" macro-uri="/my.zul"?>'
            '<zk xmlns:n="native"><splitlayout/><n:video/><n:nav/></zk>')
    out, _ = validate_with_zk_artifact(page, "zul")
    assert "requires ZK" not in out, out


def check_b6_a_component_zk10_lacks_gets_one_line_not_two():
    out, code = validate_with_zk_artifact('<zk><daterangebox/></zk>', "zul", ["--zk-version", "10"])
    assert "<daterangebox> was added in ZK 11" in out and "requires ZK" not in out, out
    out, _ = validate_with_zk_artifact('<zk><daterangebox/></zk>', "zul", ["--zk-version", "11"])
    assert "<daterangebox> requires ZK EE; the project has CE" in out, out


def check_b6_describe_names_the_required_edition():
    out, code = describe("splitlayout", "--zk-version", "11")
    assert "Edition: requires ZK EE" in out and code == 0, out
    out, _ = describe("colorbox", "--zk-version", "11")
    assert "Edition: requires ZK PE" in out, out
    out, _ = describe("grid", "--zk-version", "11")
    assert "Edition" not in out, out


CHECKS = [
    ("describe: charts/sclass    ", check_the_charts_sclass_case),
    ("describe: unknown component", check_a_component_that_does_not_exist),
    ("describe: absent != removed", check_absence_is_not_reported_as_removal),
    ("describe: accepted attrs   ", check_an_accepted_attribute_answers_yes),
    ("describe: attribute listing", check_a_bare_component_lists_its_attributes),
    ("describe: simpleContent    ", check_a_text_bearing_element_resolves_its_attributes),
    ("describe: schema wildcard  ", check_a_schema_wildcard_element_declines_to_judge),
    ("describe: pass-through     ", check_a_pass_through_element_declines_to_judge),
    ("describe: ordinary still No", check_an_ordinary_element_still_judges),
    ("L3: pass-through accepted  ", check_layer_3_accepts_documented_pass_through_markup),
    ("describe: no args = usage  ", check_no_arguments_is_still_a_usage_error),
    ("L6: out-of-bound fires     ", check_the_out_of_bound_case_fires),
    ("L6: literal items no help  ", check_literal_items_do_not_make_the_index_legal),
    ("L6: a model is no help     ", check_a_model_does_not_silence_the_rule),
    ("L6: bound index skipped    ", check_a_bound_index_is_not_judged),
    ("L6: -1 = nothing selected  ", check_minus_one_means_nothing_selected),
    ("L6: -1 not universal       ", check_minus_one_is_not_a_universal_escape_hatch),
    ("L6: past the last item     ", check_an_index_past_the_last_item_fires),
    ("L6: advice names the fix   ", check_the_advice_names_the_component_it_is_for),
    ("L6: selectbox not judged   ", check_selectbox_is_not_judged_at_all),
    ("L6: cardlayout counts cards", check_cardlayout_counts_its_cards),
    ("L7: absent without flag    ", check_layer_7_is_absent_without_the_flag),
    ("L7: wrong type flagged     ", check_a_wrong_field_type_is_flagged),
    ("L7: right type passes      ", check_the_right_field_type_passes),
    ("L7: base class declined    ", check_a_base_class_field_is_not_flagged),
    ("L7: ambiguous family       ", check_an_ambiguous_family_is_declined),
    ("L7: missing id flagged     ", check_a_wired_id_that_does_not_exist_is_flagged),
    ("L7: include silences it    ", check_an_include_silences_the_missing_id_rule),
    ("L7: commented-out @Wire    ", check_a_commented_out_wire_is_not_read_as_real),
    ("L7: line number is real    ", check_the_reported_line_is_the_real_line),
    ("L7: collection field       ", check_a_collection_field_is_skipped),
    ("L7: #id selector honoured  ", check_an_id_selector_is_honoured),
    ("L7: .class selector declined", check_a_class_selector_is_declined),
    ("L7: missing id -> selector line", check_a_missing_selector_id_reports_the_selector_line),
    ("L7: @Listen #id matches none", check_a_listen_selector_matching_nothing_fails),
    ("L7: @Listen that matches    ", check_a_listen_selector_that_matches_passes),
    ("L7: include silences @Listen", check_an_include_silences_the_listen_rule),
    ("L7: nested class skipped   ", check_a_nested_class_field_is_skipped),
    ("L7: brace in a string      ", check_a_brace_inside_a_string_does_not_hide_a_field),
    ("xsd: ZK 11 component       ", check_a_zk11_component_follows_the_target),
    ("xsd: --describe per target ", check_describe_reads_the_target_schema),
    ("ver: pom ${property}       ", check_version_from_pom_property),
    ("ver: gradle $property      ", check_version_from_gradle_property),
    ("ver: no build file default ", check_no_build_file_says_it_defaulted),
    ("ver: --zk-version wins     ", check_explicit_version_wins),
    ("L8: listed classes pass    ", check_listed_utilities_and_zclasses_pass),
    ("L8: misspelt class warns   ", check_a_misspelt_utility_is_reported_but_does_not_fail),
    ("L8: absent before ZK 11    ", check_layer_8_is_absent_before_zk11),
    ("L8: vstack hidden child    ", check_l8_vstack_with_hideable_child_is_advisory),
    ("L8: flex gap not reported  ", check_l8_flex_gap_with_hideable_child_passes),
    ("L7: unknown command fails  ", check_l7_unknown_command_fails),
    ("L7: named/plain commands   ", check_l7_named_and_plain_commands_pass),
    ("L7: default cmd / base cls ", check_l7_default_command_or_base_class_silence_it),
    ("L7: missing super call     ", check_l7_missing_super_do_after_compose_fails),
    ("L7: no handler advisory    ", check_l7_controller_without_handler_is_advisory),
    ("L9: icon on label fails    ", check_l9_icon_on_label_fails),
    ("L9: icon on span passes    ", check_l9_icon_on_span_passes),
    ("L9: duplicate id fails     ", check_l9_duplicate_id_fails),
    ("L9: id space boundaries    ", check_l9_id_space_boundaries_are_honoured),
    ("L9: literal rows + model   ", check_l9_literal_rows_beside_model_fail),
    ("L9: model + template passes", check_l9_model_with_template_passes),
    ("L9: binding outside VM     ", check_l9_binding_outside_view_model_is_advisory),
    ("L9: fragment not judged    ", check_l9_fragment_without_controller_is_not_judged),
    ("L9: MVC template var       ", check_l9_template_var_in_mvc_is_advisory),
    ("L9: mixed patterns         ", check_l9_mixed_patterns_are_advisory),
    ("L9: style / native table   ", check_l9_style_and_native_table_are_advisory),
    ("L7: unknown vm property    ", check_l7_unknown_vm_property_is_advisory),
    ("L7: vm paths skipped       ", check_l7_vm_paths_skip_another_class_and_lombok),
    ("L9: missing include fails  ", check_l9_include_of_a_missing_page_fails),
    ("L9: include unresolvable   ", check_l9_include_rule_skips_what_it_cannot_resolve),
    ("L9: no model template      ", check_l9_model_without_a_model_template_is_advisory),
    ("L9: flex child of min      ", check_l9_flex_child_of_min_parent_is_advisory),
    ("L2: tree workaround hint   ", check_l2_template_only_tree_names_the_workaround),
    ("L2: listbox/grid hints     ", check_l2_listbox_and_grid_name_their_workarounds),
    ("L2: real error, no hint    ", check_l2_a_real_schema_error_gets_no_hint),
    ("L7: setModel w/o multiple  ", check_l7_set_model_without_set_multiple_is_advisory),
    ("L7: single select skipped  ", check_l7_single_selection_listbox_is_not_judged),
    ("L7: selectedIndex + model  ", check_l7_selected_index_beside_a_model_is_advisory),
    ("L7: Series in a ViewModel  ", check_l7_series_in_a_view_model_is_advisory),
    ("L7: GroupsModelArray args  ", check_l7_groups_model_array_needs_four_type_arguments),
    ("L9: charts width           ", check_l9_charts_width_is_advisory),
    ("L9: MVC tree each.data     ", check_l9_mvc_tree_template_must_go_through_data),
    ("L5: class input exempt     ", check_l5_a_class_input_property_is_not_a_defect),
    ("L5: other property reported", check_l5_a_property_the_class_does_not_take_is_still_reported),
    ("L5: valid fixture quiet    ", check_l5_the_input_fixture_in_the_valid_corpus_has_no_advisory),
    ("L8: z-valign-* exempt      ", check_l8_zk_valign_classes_are_not_unknown_utilities),
    ("L4: ZK 11 comp + fallback  ", check_b2_layer_4_names_the_zk10_fallback),
    ("L4: ZK 11 comp, no fallback", check_b2_a_component_without_a_fallback_still_says_added),
    ("L4: silent on an 11 target ", check_b2_nothing_is_said_for_an_11_target),
    ("describe: added in ZK 11   ", check_b2_describe_names_the_fallback),
    ("L7: PASS says not checked  ", check_m5_a_layer_7_pass_says_what_it_does_not_check),
    ("L7: ListModel in a template", check_b3_a_list_model_getter_bound_in_a_template_is_flagged),
    ("L7: ListModel field as List", check_b3_a_list_model_field_returned_as_a_list_is_flagged),
    ("L7: plain List getter quiet", check_b3_a_plain_list_getter_is_silent),
    ("L7: copied field quiet     ", check_b3_a_copy_of_the_field_is_silent),
    ("L7: model outside template ", check_b3_a_list_model_outside_a_template_is_silent),
    ("L9: event.value, typed box ", check_b4_event_value_on_a_typed_input_is_advisory),
    ("L9: all typed boxes, events", check_b4_every_typed_input_and_both_events_are_judged),
    ("L9: textbox/other quiet    ", check_b4_a_text_input_and_other_events_are_silent),
    ("L8: button variant typo    ", check_b5_a_button_variant_typo_gets_a_did_you_mean_on_zk11),
    ("L8: real variants quiet    ", check_b5_real_variants_and_button_parts_are_silent_on_zk11),
    ("L4: ZK 11 variant on ZK 10 ", check_b5_a_variant_on_zk10_says_variants_are_zk11),
    ("L4: ZK 10 typo/other quiet ", check_b5_zk10_stays_silent_on_a_typo_and_on_zk11_names_elsewhere),
    ("L4: CE project, PE/EE comp ", check_b6_a_ce_project_is_told_what_needs_pe_or_ee),
    ("L4: PE project, EE only    ", check_b6_a_pe_project_is_told_only_about_ee),
    ("L4: EE project quiet       ", check_b6_an_ee_project_is_told_nothing),
    ("L4: unknown edition quiet  ", check_b6_no_build_file_or_no_zk_dependency_is_unknown),
    ("L4: own/native comp quiet  ", check_b6_a_page_defined_or_native_element_is_not_accused),
    ("L4: B2 and B6 not doubled  ", check_b6_a_component_zk10_lacks_gets_one_line_not_two),
    ("describe: edition          ", check_b6_describe_names_the_required_edition),
    ("L7: not-run hint           ", check_d3_a_page_naming_a_controller_gets_one_hint_line),
    ("L7: no hint without source ", check_d3_no_hint_when_the_page_names_no_controller_source),
]


def main():
    return run_checks(CHECKS)


if __name__ == "__main__":
    sys.exit(main())
