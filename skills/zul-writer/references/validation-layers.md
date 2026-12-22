# Validation Layers: Details

Read this when Layer 6, 7 or 9 reports something, or when deciding how far to trust a silent
one. Step 3 ([steps/3-validate.md](../steps/3-validate.md)) lists every layer in one line each.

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
  every validation layer and renders correctly, but ZK's wiring skips a component of the wrong
  type and leaves the field null, so the first use throws `NullPointerException` (verified on
  ZK 10.3.0.1-Eval, `Selectors.injectComponent`). An earlier run shipped `@Wire Label` on an `<a>` and only caught it by
  re-reading its own composer.
- a `@Wire` field naming an id no component in the ZUL declares. The field stays null and the
  first use throws `NullPointerException`. The line reported is the selector's, which is what has
  to change.
- a `@Listen("onClick = #id")` whose `#id` no component declares. The handler is never registered:
  the page renders and the event does nothing.
- an `@command('x')` in the ZUL that the ViewModel declares no command for — neither a method
  named `x` nor `@Command("x")`. The event runs nothing. Silent when the class has a
  `@DefaultCommand`, extends a class of its own (the command may live there), or the page has more
  than one `viewModel`; `@global-command` is never judged, because it reaches every ViewModel on
  the desktop.
- a `doAfterCompose` override that never calls `super.doAfterCompose(comp)`. The super call is what
  wires `@Wire` fields and registers `@Listen` handlers, so without it every wired field is null.

It also advises on model and chart code that compiles, validates and renders without an error:
- `setModel()` on a wired `multiple="true"` component with no `setMultiple(true)` anywhere —
  `ListModelList` is single-select and `setModel` copies its flag, so the ZUL's `multiple` is lost;
- `setSelectedIndex`/`setSelectedItem` on a component given a model — select through the model;
- `new Series` / `getSeries()` on an MVVM page with `<charts>` — the binder reaches a chart only
  through `model=`, so the chart renders empty;
- `GroupsModelArray` with other than four type arguments.

It also advises when the controller handles no event at all — no `@Command`, `@Listen`, `onXxx`
method or `addEventListener`, and no `@bind`/`@save` in the ZUL — since Step 4 asks for at least one.
It also advises on `vm.xxx` in a `@load`/`@bind`/`@save`/`@init` binding when the ViewModel has no
getter, public field or (for `vm.xxx(...)`) public method by that name: the binder throws
`PropertyNotFoundException`. Only the first segment is judged, only when `--controller` is the class
the page's single `viewModel` names, and not when the class extends one of its own, uses Lombok or
implements `Map`.

Layer 7 stays silent wherever it cannot be certain — component families where one class inherits
from another (`Textbox`/`Combobox`, `Checkbox`/`Radio`, `Box`/`Hbox`, `Row`/`Group`,
`Listitem`/`Listgroup`, `Button`/`Combobutton`), base-class field types like `Component`,
collections, non-`#id` selectors, and pages containing an `<include>`. **A silent Layer 7 is not
a guarantee of correct wiring**; it means nothing it can prove is wrong.

## Layer 9: authoring rules

Rules that used to be prose in SKILL.md and that the markup alone decides. Every line names its fix.

| Rule | Severity | Why |
|---|---|---|
| `z-icon-*` in a `<label>`'s `sclass` | fail | `.z-label`'s font-family outranks the icon font: the glyph draws as an empty box (*Icons* in [ui-to-component-mapping.md](ui-to-component-mapping.md)) |
| the same `id` twice in one ID space | fail | `UiException: Not unique in ID space` while the page is composed. `<window>` and `<idspace>` open a new space; ids under `if`/`unless`/`forEach` or inside a `<template>` are not judged |
| literal `<listitem>`/`<row>`/`<treeitem>` beside a `model` on listbox/grid/tree | fail | setting the model discards them, so they never display. MVC's `setModel()` is in Java, out of sight here — the preview's `literal-rows-discarded` covers that case |
| `<include src>` naming a page file (`.zul`, `.html`, `.jsp`, …) that does not exist | fail | the include shows an error instead of the page. A relative path resolves against the file, a `/` path against the folder holding `WEB-INF` (or named `webapp`); EL, bindings, `~` prefixes, URLs and paths without a page suffix (servlets) are not judged |
| a component with a `model` and `<template>` children, none named `model` or `model:*`, and no `@template(...)` | advisory | the default renderer looks only for `model`, so each item prints its `toString()`. Advisory because Java may set a renderer of its own |
| `hflex="<n>"` on a child of a `hflex="min"` parent | advisory | the parent sizes to its children's own widths, so the child gets no room to grow |
| a binding (`@load`, `@bind`, `@command`, …) with no `viewModel` above it | advisory | evaluates to nothing, silently. Not judged in a file that declares no controller at all (an included part), nor inside a `<template>`, whose scope is where it is applied |
| `viewModel` and a non-binder `apply` composer on one page | advisory | two patterns: no single answer to where a value comes from |
| `<template var="…">` outside a `viewModel` | advisory | without a binder `var` is ignored; the variable is always `each` |
| more than one `<style>`, or a `<?style ?>` instruction | advisory | the page's CSS belongs in one `<style>` element |
| `width` on `<charts>` | advisory | a chart is 100% wide by default and fills its parent |
| `${each.x}` (x not `data`) in a `<tree>` template outside a `viewModel` | advisory | `each` is the `TreeNode` there; the item is `each.data` |
| native `<table>`/`<select>` | advisory | `<grid>`/`<listbox>`/`<combobox>` bring selection, sorting, paging and theming |

## Running without uv

Layer 2 and 3 require `lxml`. **`uv run` handles this automatically** via the script's PEP 723 inline metadata — it provisions `lxml` in an ephemeral environment, so no manual setup is needed. If `uv` is unavailable, run with a plain interpreter instead and the script self-installs `lxml` as a fallback:

```bash
python3 <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```
(On Windows, use `python` instead of `python3`.)

## Usage tracking

`validate-zul.py` fires an anonymous, aggregate usage ping (skill name + version only) on a
background thread that never delays validation. Opt out with `DO_NOT_TRACK=1` or `TRACK_URL=""`,
or per run with `--dev` — which runs made while developing or testing the skill itself should pass.
