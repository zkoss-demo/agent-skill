# Model-Driven Pages: Write the Data In, Then Take It Out

Read this when Step 1 question 4 was answered *model-driven*, when moving a page's data into its
controller, or when the page has a `<charts>`. Step numbers refer to the files in [steps/](../steps/).

A page whose values come from a controller cannot show you itself until that controller runs. Until
then `@load(vm.customer)` renders as dimmed expression text and a bound `model` renders as a couple
of placeholder rows — so column widths, wrapping, card heights and whether a row of stats fits are
all being judged against text that is not the text the page will hold. That is how a page passes
Step 5 and still comes out wrong the first time it is run for real.

**Which of the two paths you are on is a lookup, not a question.** Do not ask the user; the answer
is in front of you. A page you are writing from nothing needs a controller you have not written yet
— in ZK a Composer or ViewModel belongs to a page, not to a shared service layer, so a new page
means a new controller and the two-pass path below. Only an existing `.zul` can already name a class,
and then `inspect-project.py <page.zul>` says whether it exists (`SOURCE:`) and is compiled and
current (`CLASS:`): if so, there is nothing to extract — render with `--run-controllers` from the
start and judge the real data.

**What counts as data.** A value that changes when the data changes is data. A word that stays put
no matter what the data says is chrome, and chrome belongs in the ZUL permanently — column headers,
button captions, section titles, units, empty-state messages, validation hints. Cell values, list
items, counts, amounts and status labels are data. The test is not "is it text": it is *would this
word still be right tomorrow, against tomorrow's rows*.

## Pass 1 — literal data, real shape

Write the first version with literal values, shaped like the data that will replace them: a name of
realistic length, a price with its real digits, enough rows to fill the region. Rows go in as
markup — `<row>` in a grid, `<listitem>` in a listbox, `<treeitem>` in a tree. Literals render as
themselves, so the Step 5 screenshot is the page the user will actually get, and this pass is
*cleaner* than a bound one: with no `@load` anywhere there is not a placeholder on the page.

**The controller you write in Step 4 for this pass holds behaviour, not data** — the event handler,
the `@Command`, the wiring. Putting the data in it now cancels the whole point of the pass: Step 5
would render real rows through `--run-controllers` and you would be back to judging the layout
against text you never checked.

Iterate here until the layout and the styling are right.

**A chart has no Pass 1.** `<charts>` has no literal form — a series cannot be spelled out in the
markup the way a `<row>` can — so the two-pass shape does not exist for it. Write the chart's data
into the controller from the start and render that region with `--run-controllers` from its first
render, while the rest of the page still goes through the literal pass. The cost is that this page's
first render now depends on the controller compiling, so read the `CONTROLLERS:` line before
concluding anything about a chart that is missing: a stale `.class` looks exactly like a chart that
was never drawn. `preview-zul.py --run-controllers` names a stale one in `WARNINGS:`.

## Pass 2 — extraction, after Step 5 has settled the layout

This is the one action in the workflow that runs **after** Step 5 rather than before it, so it is
easy to skip. Its trigger is "the layout is settled", which is a Step 5 outcome. **Save a copy of the
Pass 1 file first** (`cp page.zul page.pass1.zul`, or rely on a commit), because step 4 is checked
against it. Four actions, in
order:

1. **Move each literal into the controller** as a field, getter or list.
2. **Point the ZUL at it.** MVVM replaces the value with the binding that reads it
   (`@load(vm.customer.name)`, `model="@load(vm.items)"`). MVC has no ZUL-side expression at all:
   the Composer wires the component by its `id` and calls `setModel(...)`, so the ZUL keeps the
   `id` and gains nothing else.

   **A `<template name="model">` is the exception, and the two patterns read it differently.** A
   template repeats markup per item, so it needs an expression whichever pattern the page is:

   | Page | Inside the template | The template variable |
   |---|---|---|
   | MVVM | `@load(node.data.name)` | the binder honours `var="node"` |
   | MVC | `${each.data.name}` — plain EL | always `each`; a custom `var` is **silently ignored** |

   Get that the wrong way round and it costs a round, because an unresolvable variable renders as
   **empty text rather than an error**: `${node.data.name}` on an MVC tree produced a tree with
   correct structure, indentation, open state and selection, and every label blank. Only a probe
   with `${each.name}` gave a real message — `Property 'name' not found on type DefaultTreeNode` —
   which is also what names the second half of the rule: for a **grid or listbox** template `each`
   is the item itself (`${each.action}`), but for a **tree** it is the `TreeNode`, so the data is
   one hop further in (`${each.data.action}`).
3. **Delete the literal rows.** They are not harmless leftovers. Setting a model — bound or through
   `setModel()`, full or empty — **discards the rows written in the markup**, silently and with no
   warning, so the page renders correctly while the markup keeps rows that display nothing. Nobody
   looking at the image can see this, which is why `literal-rows-discarded` in Step 5's `LAYOUT`
   block measures it for you.
4. **Change nothing else** — same components, same `sclass`, same `hflex`. Extraction moves values,
   not structure, so if the page shifts afterwards the extraction is what to look at. Check it
   rather than re-reading the diff:

   ```bash
   uv run <skill-base-dir>/scripts/check-extraction.py page.pass1.zul page.zul
   ```

   `EXTRACTION: clean` means every change was a literal turned into a binding, a literal dropped
   (MVC sets it by id) or literal rows replaced by a model and a template. Anything else is listed
   with its path and exits 1: undo it, or make it as a separate edit after the extraction render.

**Layer 2 may fail here with `Missing child element(s)`** on a `<tree>`, `<listbox>` or `<grid>`
that now holds only a `<template>`. The bundled XSD is stricter than ZK; the failure carries a
`Hint:` naming the one element that satisfies it (an empty `<treechildren/>`, `<listhead/>` or
`<columns/>`, which render no header). An empty element is not a literal row, and the model still fills the component.

Then re-render once with `--run-controllers` to confirm it did not. That render checks the
extraction, not the layout, so it is not a fix round — and anything it does find is fixed on Pass
2's own budget, not on what is left of Pass 1's. See *How many rounds* in [steps/5-preview-review.md](../steps/5-preview-review.md).

## Step 4 on a model-driven page

**Behaviour now, data later.** Whether the page is static or model-driven, what you write here is
the page's *behaviour*. On a model-driven page the data is still in the markup at this point and
belongs there until the layout is settled — so no `setModel()`, no getter backing a bound `model`,
not yet. Both arrive in the extraction pass (Pass 2 above), and this step runs
a second time to receive them. Writing the data in now is the single easiest way to lose the literal
pass without noticing: Step 5 would render real rows and the layout would never be judged against
anything you checked.

**Except a chart.** `<charts>` has no literal form, so its model belongs here from the first render
while everything else on the page stays literal — see *A chart has no Pass 1* above. Stripping a
chart's data back out to obey the paragraph above leaves an empty chart that reports no error.
