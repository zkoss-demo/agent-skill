#!/usr/bin/env python3
"""
Contract checks for skills/zul-writer/scripts/check-extraction.py.

Pass 2 of a model-driven page (references/model-driven-pages.md) moves literal values into
the controller and must "change nothing else". That rule was prose the agent had to hold;
the script compares the Pass 1 file with the Pass 2 file and lists every change that is not
one of the extraction's own moves: a literal value becoming a binding, a literal value
dropped (MVC sets it from Java), literal rows replaced by a model and a template.

No browser, no network. Run with:
    python3 test/run-extraction-tests.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from _harness import run_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKER = REPO_ROOT / "skills" / "zul-writer" / "scripts" / "check-extraction.py"

PASS1 = """<zk>
  <window viewModel="@id('vm') @init('demo.VM')" sclass="orders">
    <label sclass="title" value="Acme Corp"/>
    <listbox id="items" hflex="1">
      <listhead><listheader label="Product"/></listhead>
      <listitem><listcell label="Widget"/></listitem>
      <listitem><listcell label="Gadget"/></listitem>
    </listbox>
    <grid>
      <columns><column label="Qty"/></columns>
      <rows><row><label value="3"/></row></rows>
    </grid>
    <tree>
      <treechildren><treeitem label="Root"/></treechildren>
    </tree>
  </window>
</zk>
"""

PASS2 = """<zk>
  <window viewModel="@id('vm') @init('demo.VM')" sclass="orders">
    <label sclass="title" value="@load(vm.customer.name)"/>
    <listbox id="items" hflex="1" model="@load(vm.items)">
      <listhead><listheader label="Product"/></listhead>
      <template name="model"><listitem><listcell label="@load(each.name)"/></listitem></template>
    </listbox>
    <grid model="@load(vm.rows)">
      <columns><column label="Qty"/></columns>
      <template name="model"><row><label value="@load(each.qty)"/></row></template>
    </grid>
    <tree model="@load(vm.tree)">
      <treechildren/>
      <template name="model"><treeitem label="@load(node.data)"/></template>
    </tree>
  </window>
</zk>
"""


def check(before, after):
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "pass1.zul", Path(tmp) / "pass2.zul"
        a.write_text(before, encoding="utf-8")
        b.write_text(after, encoding="utf-8")
        result = subprocess.run([sys.executable, str(CHECKER), str(a), str(b)],
                                capture_output=True, text=True, timeout=60)
    return result.stdout + result.stderr, result.returncode


def check_a_clean_extraction_passes():
    out, code = check(PASS1, PASS2)
    assert "EXTRACTION: clean" in out, out
    assert "1 value bound" in out and "3 literal-row groups replaced by a model" in out, out
    assert code == 0, (code, out)


def check_a_changed_class_is_reported():
    out, code = check(PASS1, PASS2.replace('sclass="title"', 'sclass="title big"'))
    assert "EXTRACTION: 1 unexpected change" in out, out
    assert 'sclass: "title" -> "title big"' in out, out
    assert code == 1, code


def check_a_changed_flex_and_an_added_component_are_reported():
    after = PASS2.replace('hflex="1" model', 'hflex="2" model').replace(
        '<label sclass="title"', '<separator/>\n    <label sclass="title"')
    out, code = check(PASS1, after)
    assert 'hflex: "1" -> "2"' in out, out
    assert "separator" in out, out
    assert code == 1, code


def check_a_literal_changed_to_another_literal_is_reported():
    """Extraction moves a value; it does not edit it."""
    out, code = check(PASS1, PASS2.replace('value="@load(vm.customer.name)"', 'value="Acme Inc"'))
    assert 'value: "Acme Corp" -> "Acme Inc"' in out, out
    assert code == 1, code


def check_mvc_dropping_a_literal_is_expected():
    """MVC has no ZUL-side expression: the Composer sets the value by id."""
    before = '<zk><window apply="demo.C"><label id="name" value="Acme"/></window></zk>'
    after = '<zk><window apply="demo.C"><label id="name"/></window></zk>'
    out, code = check(before, after)
    assert "EXTRACTION: clean" in out and "1 literal dropped" in out, out
    assert code == 0, code


def check_rows_kept_beside_a_model_are_reported():
    """Literal rows left in place beside the new model are the defect Layer 9 also fails."""
    after = PASS2.replace('<template name="model"><listitem>',
                          '<listitem><listcell label="Widget"/></listitem>'
                          '<template name="model"><listitem>')
    out, code = check(PASS1, after)
    assert "listitem" in out and code == 1, out


CHECKS = [
    ("clean extraction passes     ", check_a_clean_extraction_passes),
    ("changed class reported      ", check_a_changed_class_is_reported),
    ("flex / added component      ", check_a_changed_flex_and_an_added_component_are_reported),
    ("literal edited reported     ", check_a_literal_changed_to_another_literal_is_reported),
    ("MVC literal dropped is ok   ", check_mvc_dropping_a_literal_is_expected),
    ("rows kept beside model      ", check_rows_kept_beside_a_model_are_reported),
]


if __name__ == "__main__":
    sys.exit(run_checks(CHECKS))
