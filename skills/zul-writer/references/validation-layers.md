# Validation Layers: Details

Read this when Layer 6 or Layer 7 reports something, or when deciding how far to trust a silent
one. SKILL.md Step 3 lists every layer in one line each.

## Layer 6: runtime semantics

- Layer 6: runtime semantics — markup that is legal by every static measure and still throws while
the page is being built. Today that is a literal `selectedIndex`: `<combobox selectedIndex="0"/>`
passes Layers 1-5 and dies with `Out of bound: 0 while size=0`. The index is applied before the
component's own children are attached, before any controller runs and before the binder sets a
model — so on `combobox`, `listbox`, `radiogroup` and `tabbox` it throws **whatever the markup
says**. Writing the items out does not help, and neither does `model="..."`: a model-driven
`<listbox model="@load(vm.items)" selectedIndex="0">` throws identically. Express the selection
instead — `value="..."` on a readonly combobox, `selected="true"` on the `<listitem>` / `<radio>`
/ `<tab>`, or a controller call after the model is in place.
**`selectedIndex="-1"` is not the universal escape hatch it reads as.** Measured identically on
ZK 9.6.6 and ZK 10.3.0.1: `<tabbox selectedIndex="-1">` still dies with `No tab at all`, because
the setter wants a `<tabs>` child that does not exist yet — no literal value is safe on a tabbox.
`<cardlayout selectedIndex="-1">` dies with `Out of bound: -1 while size=2`: its cards *are*
attached first, so it bounds-checks the value and has no "nothing selected" state; a card index
inside `0..cards-1` is fine. `selectbox` tolerates every literal value, with a model and without
one, so the layer says nothing about it at all.

## Layer 7: controller cross-check

It reports two defects that **nothing else in this workflow can see** — not the other layers, not
the Step 5 render:
- a `@Wire` field whose type is a different component than the id it names. This compiles, passes
  every validation layer, renders correctly, and then throws `ClassCastException` the first time
  the field is used. An earlier run shipped `@Wire Label` on an `<a>` and only caught it by
  re-reading its own composer.
- a `@Wire` field naming an id no component in the ZUL declares. The field stays null and the
  first use throws `NullPointerException`.

Layer 7 stays silent wherever it cannot be certain — component families where one class inherits
from another (`Textbox`/`Combobox`, `Checkbox`/`Radio`, `Box`/`Hbox`, `Row`/`Group`,
`Listitem`/`Listgroup`, `Button`/`Combobutton`), base-class field types like `Component`,
collections, non-`#id` selectors, and pages containing an `<include>`. **A silent Layer 7 is not
a guarantee of correct wiring**; it means nothing it can prove is wrong.

## Running without uv

Layer 2 and 3 require `lxml`. **`uv run` handles this automatically** via the script's PEP 723 inline metadata — it provisions `lxml` in an ephemeral environment, so no manual setup is needed. If `uv` is unavailable, run with a plain interpreter instead and the script self-installs `lxml` as a fallback:

```bash
python3 <skill-base-dir>/scripts/validate-zul.py --zk-version <detected-version> <path-to-zul-file>
```
(On Windows, use `python` instead of `python3`.)
