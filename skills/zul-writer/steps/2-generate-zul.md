# Step 2: Generate a ZUL File

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

## Generation Guidelines

1. **Map UI elements** with [references/ui-to-component-mapping.md](../references/ui-to-component-mapping.md).
   Prefer ZK components over native HTML; use `<borderlayout>`, `<vlayout>`, `<hlayout>` for layout.
2. **Style through classes, not `style` attributes.** Order of preference, top first: the
   component's own `hflex`/`vflex`/`width`/`spacing` → on ZK 11+ a Marble utility class (names only
   from the Step 1 manifest, question 1 of [1-clarify.md](1-clarify.md)) → a prefixed page class in **one** `<style>` element (not `<?style ?>`),
   attached with `sclass` → an inline `style` only for a value that exists at runtime
   (`style="@load(...)"`). A `style` attribute outranks every stylesheet rule, so the page can no
   longer be themed and no `:hover`/`@media` rule reaches it. When a class seems not to work, the
   theme is out-specifying it: qualify the selector rather than reaching for `style`. Details and
   examples: [references/styling.md](../references/styling.md).
3. **Ask the schema before you write — it is bundled, exact, and free.** Before using a component
   or attribute you have not used before:

   ```bash
   uv run <skill-base-dir>/scripts/validate-zul.py --describe <component> [--attr <name>] --zk-version <detected-version>
   # Does <charts> take sclass?  -> no: className or zclass
   # Does <togglebutton> exist in ZK 10?  -> no such component
   ```

   The usual failure is not ignorance of how to build a grid but picking the wrong one of three
   half-remembered spellings; validation catches that a whole round later. An attribute absent from
   the printed list is not accepted. `--zk-version` picks `zul-11.xsd` for 11+, `zul-10.xsd`
   otherwise; there is no ZK 9 schema, so for ZK 9 its absences are suggestive, not conclusive.
4. **ZK documentation**: the `zk-doc` MCP server (`search_zk_docs`) if available, and the
   [ZK Javadoc](https://www.zkoss.org/javadoc/latest/zk/) for properties and events.
5. **Best practices**:
   - Prefer `hflex`/`vflex` over fixed pixel widths. `hflex="min"` sizes a component to its content —
     e.g. a `<button>` beside an `hflex="1"` field ([assets/flexible-sizing.zul](../assets/flexible-sizing.zul)).
   - Use meaningful IDs and follow the [assets/template.zul](../assets/template.zul) structure.
   - **A plain `<button>` is the theme's primary (filled) style.** Write that only on the one main
     action of each view or dialog; give every other button a variant when you write it — on ZK 11
     `sclass="z-button-outlined"` or `z-button-text`, a destructive one `z-button-outlined-error`
     (*Button variants* in [references/styling.md](../references/styling.md)). Not
     `z-button-secondary`, a dark fill that competes with the main action. A row of navigation
     buttons with no main action is outlined too.
   - **Never put `--` inside an XML comment** — it is a hard parse error. Write separators with `=`:
     `<!-- ===== Left column ===== -->`.
6. **MVVM binding expressions** — ZK reads `@load(...)` as `value=<EL>, key=<EL>, …` (no `${}`;
   extra `key=` pairs are command or converter arguments), so a bare `=` inside the expression
   splits it: the annotation silently gets no value (`loadExpr is null` once the binder runs) or
   the page fails to build. Each form below was rendered and checked:
   - Compare with `eq ne lt le gt ge`, combine with `and or not empty` — never `==`, `!=`, `<=`, `>=`:
     `@load(vm.count ne 0 and not empty vm.items)`.
   - Concatenate with `+=` only inside its own parentheses: `@load((vm.count += ' items'))`,
     `@load(inv.overdue ? (inv.days += ' days') : 'Not due')`. For formatting, prefer a getter.
   - Quote strings with `'…'` inside the `"…"` attribute, never `\'` (a parse error).
   - `@command('save', item=each)` goes on an `onXxx` event attribute only; value attributes take
     `@load`/`@bind`/`@save`.
   Anything else: `search_zk_docs` "EL expression data binding". Step 5's `BINDINGS:` checks
   every annotation with ZK's own parser. Rules that check cannot see (command arguments, notifying a
   bound expression): *MVVM binding pitfalls* in
   [references/controller-guidelines.md](../references/controller-guidelines.md).
7. **Edit files with your editor tool, not `sed -i`.** BSD `sed -i` on macOS reads the next argument
   as a backup suffix, so `sed -i 's/…/'` fails and the file stays unchanged. After any scripted edit,
   confirm the change landed (`grep -n`, plus `grep -n "\\\\'"` for a stray `\'`) before you render.

## Model-driven pages: write the data in, then take it out

Read [references/model-driven-pages.md](../references/model-driven-pages.md) when question 4 was
answered *model-driven*, when moving a page's data into its controller, or when the page has a
`<charts>`. In short: literal data first, settle the layout in Step 5, then move the data into the
controller and re-render with `--run-controllers` — except a chart, whose data is in the controller
from the first render, and an existing page whose controller already compiles, which has nothing to
extract.

## Layout & Component Patterns

- Structure: [template](../assets/template.zul), [MVC](../assets/mvc-sample.zul),
  [MVVM](../assets/mvvm-pattern-structure.zul)
- Sizing & layouts: [flexible sizing](../assets/flexible-sizing.zul),
  [borderlayout](../assets/borderlayout-example.zul)
- MVVM patterns: [form with validation](../assets/form-validation-mvvm.zul),
  [data grid with selection](../assets/data-grid-selection-mvvm.zul),
  [master-detail](../assets/master-detail-mvvm.zul), [dialog/popup](../assets/dialog-popup-mvvm.zul)
