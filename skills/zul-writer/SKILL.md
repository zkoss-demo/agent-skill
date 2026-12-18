---
name: zul-writer
description: >
  Generates ZK Framework ZUL pages (.zul) through a structured 5-step workflow: requirements clarification, ZUL generation, validation, controller generation, and a rendered-image self-review.
  Every step also stands alone, so use this skill for a single step too — validating an existing .zul, writing the Composer/ViewModel for a page that already exists, or just rendering a .zul to a preview PNG without touching it.
  Supports both MVC (Composer-based) and MVVM (ViewModel-based) patterns, ZK 9/10/11 (including ZK 11's Marble utility classes), and visual analysis for screenshot-to-ZUL conversion.
  Use when the user asks to create a ZUL page, build ZK UI components (forms, grids, dashboards, borderlayouts), convert an image/mockup to ZUL code, edit or extend an existing ZUL page, move a page's hard-coded data into a Composer/ViewModel, validate/fix a .zul that errors, preview/screenshot/see what a ZUL page looks like, or work out why a rendered page looks wrong — a blank icon, a clipped label, an element that is not there, a colour or width nobody asked for.
license: MIT
compatibility: >
  Designed for Claude Code, Gemini CLI, and GitHub Copilot/Cursor.
  Requires access to local skills/zul-writer/assets/ and skills/zul-writer/references/ directories.
metadata:
  author: hawk
  version: "3.17.4"
---
# ZUL Writer

## Workflow Overview

1. **Clarify Requirements** — page purpose, pattern, layout
2. **Generate ZUL**
3. **Validate ZUL**
4. **Generate Controller Class** — ViewModel or Composer
5. **Preview & Self-Review** — render the page to an image and check it against the requirements

**Alternative entry**: given a UI image (screenshot/mockup), first do the visual analysis in
*From a mockup* in [references/ui-to-component-mapping.md](references/ui-to-component-mapping.md).

All scripts live in this skill's base directory (the "Base directory for this skill:" header) and run
as `uv run <skill-base-dir>/scripts/<script>.py`.

### Run only the steps the request needs

The five steps are entry points, not a chain. Someone who hands you a finished `.zul` and asks what
it looks like wants Step 5 and nothing else — interviewing them about MVC vs MVVM, or "improving"
their markup on the way past, costs them a page they were happy with.

| What the user asks | Steps to run |
|---|---|
| "Build me a page that…", "turn this mockup into ZUL" | 1 → 5, the whole workflow |
| "Preview / screenshot / show me what `foo.zul` looks like" | 5 |
| "Why is this icon a blank box / this label clipped / this section missing?" | 5, then `--probe` the element |
| "Is this ZUL valid?", "why won't this page parse?" | 3 |
| "Does ZK 10 have a `<togglebutton>`?", "can `<charts>` take `sclass`?" | neither — answer from the schema with `--describe` (Step 2, guideline 3) |
| "Write the ViewModel for this page" | 4 |
| "Move this page's data into a ViewModel/Composer" | the extraction pass in Step 2 → 4 → 5 with `--run-controllers` |
| "Add a column to this grid", "make the sidebar narrower" | 2 on the existing file → 3 → 5 if the change is visible |
| "Build a page for this ViewModel/Composer we already have" | 1 → 5, nothing to extract — see *Model-driven pages* in Step 2 |

**A model-driven page runs Step 5 twice, and the second time is not a fix round**: 1 → 5 settles the
layout on literal data, then 2 → 4 → 5 once more moves the data into the controller and checks it.
That last loop runs backwards through the numbers, which is why it gets forgotten.

**"Why does this look wrong?" is a diagnosis request, not a validation one.** `<label
sclass="z-icon-bell"/>` is valid ZUL, so Step 3 reports the page clean — which is how a real defect
gets closed as "no problem found". Only a render sees what the browser did: go to Step 5 and probe
the element so a measurement names the cause before you touch the markup. Naming the cause is the
whole answer to a "why"; the edit is a separate question, and it is the user's to ask.

**Read skipped steps' answers out of the file, not an interview.** An existing `.zul` states its
pattern, layout and ZK version more reliably than the user would; `inspect-project.py <page.zul>`
(Step 1) prints its pattern, controllers and where their source and compiled class are. Ask only
what you genuinely cannot infer.

**Called in for one step, report rather than rewrite.** Validating or rendering a page you did not
write surfaces things nobody asked you to change. Say what you found, make only the edit that was
requested, and wait to be told to fix the rest. The exception is a defect that blocks the step itself
— a page that will not parse cannot be rendered — so name it and offer the fix. This holds for every
step below.

---

## Step 1: Clarify User Requirements

Ask only what is still open. A version in `pom.xml`, a pattern visible in the markup, a layout
described in the prompt — re-asking those reads as though you did not look. **Read the project
first, with a script rather than by opening files:**

```bash
uv run <skill-base-dir>/scripts/inspect-project.py <project-root | page.zul>
```

It prints one `KEY: value` line per fact — `ZK_VERSION`, `ZK_EDITION` (ce/pe/ee), `ZKCHARTS`,
`THEME`, `DENSITY`, `WEBAPP`, the project's `PATTERN` and the `USE` it implies — and, given a
`.zul`, `PAGE_PATTERN` and each `CONTROLLER` with its `SOURCE` and `CLASS` (marked `STALE` when the
source is newer than the compiled class). Questions 1, 3, 6 and 7 start from these lines.

### Questions to Ask

1. **ZK Version** — from `ZK_VERSION:`. If it fell back to the default, ask: 9 or before / 10.x / 11.x.
   **ZK 11+: fetch the utility-class list now** — Marble's `z-*` classes differ between versions and
   the skill carries no copy; read [references/marble-utility-classes.md](references/marble-utility-classes.md)
   and run the command in its *Fetching the list*.
2. **Page Purpose** — data entry form, data list/grid, dashboard, dialog/popup, master-detail,
   search and results, other.
3. **MVC or MVVM** — present both with equal weight, neither marked "(Recommended)":
   - **MVVM**: ViewModel with `@bind`/`@command` data binding — testable, needs more ZK familiarity.
   - **MVC**: Composer applied with `apply` and wired components — straightforward, beginner-friendly.

   The line is exact: MVC applies a Composer (`apply="com.foo.MyComposer"`); MVVM sets a ViewModel
   (`viewModel="@id('vm') @init('com.foo.MyVM')"`) and uses `@load`/`@bind`/`@command`. Either
   controller governs its component and every descendant. **Write one pattern per page**: a mixed
   page has no single answer to "where does this value come from", which extraction and the Step 5
   review both depend on. If the user asks for both, ask which one the page's data should follow.
4. **Static data or model-driven** — ask it on its own; it decides where *data* lives, as MVC/MVVM
   decides where *behaviour* lives, and it changes the order of work.
   - **Static**: text and rows written in the ZUL (`<row>`, `<listitem>`, `<treeitem>`). Right for a
     layout, mockup, demo — anything whose content is fixed.
   - **Model-driven**: the controller supplies them (`setModel()` in a Composer, or a bound `model`
     and `@load` in a ViewModel). Right for anything backed by real data.

   A component gets its rows from one source: setting a model silently discards rows written in the
   markup. Either answer still gets a Step 4 controller; model-driven pages take two passes (Step 2).
5. **Layout** — borderlayout, vlayout, hlayout, grid-based, tabbox, combined.
6. **ZK Charts** (only when needed) — read `ZKCHARTS:` and follow
   [references/charts-guidelines.md](references/charts-guidelines.md) before writing chart code.
7. **Theme and density** — from `THEME:`/`DENSITY:`. For a data-dense page not already `compact`,
   suggest compact density: see *Theme and density* in [references/styling.md](references/styling.md).

### When there is no one to ask

A scripted run, a batch job or a user who has gone quiet is not a reason to stop, and not a licence
to invent answers: every question has a stated default, and question 3 first checks what the
project's existing pages do. Read [references/unattended-defaults.md](references/unattended-defaults.md)
for the defaults and the `detect-pattern.py` scan. **Name every default you used, in the final report.**

---

## Step 2: Generate a ZUL File

### Generation Guidelines

1. **Map UI elements** with [references/ui-to-component-mapping.md](references/ui-to-component-mapping.md).
   Prefer ZK components over native HTML; use `<borderlayout>`, `<vlayout>`, `<hlayout>` for layout.
2. **Style through classes, not `style` attributes.** Order of preference, top first: the
   component's own `hflex`/`vflex`/`width`/`spacing` → on ZK 11+ a Marble utility class (names only
   from the Step 1 manifest) → a prefixed page class in **one** `<style>` element (not `<?style ?>`),
   attached with `sclass` → an inline `style` only for a value that exists at runtime
   (`style="@load(...)"`). A `style` attribute outranks every stylesheet rule, so the page can no
   longer be themed and no `:hover`/`@media` rule reaches it. When a class seems not to work, the
   theme is out-specifying it: qualify the selector rather than reaching for `style`. Details and
   examples: [references/styling.md](references/styling.md).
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
     e.g. a `<button>` beside an `hflex="1"` field ([assets/flexible-sizing.zul](assets/flexible-sizing.zul)).
   - Use meaningful IDs and follow the [assets/template.zul](assets/template.zul) structure.
   - **A plain `<button>` is the theme's primary (filled) style.** Write that only on the one main
     action of each view or dialog; give every other button a variant when you write it — on ZK 11
     `sclass="z-button-outlined"` or `z-button-text`, a destructive one `z-button-outlined-error`
     (*Button variants* in [references/styling.md](references/styling.md)). Not
     `z-button-secondary`: it is a dark filled button, and judges read Back, Cancel and week
     navigation in it as competing with the main action on all four pages that used it. A row of navigation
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
   [references/controller-guidelines.md](references/controller-guidelines.md).
7. **Edit files with your editor tool, not `sed -i`.** BSD `sed -i` on macOS reads the next argument
   as a backup suffix, so `sed -i 's/…/'` fails and the file stays unchanged. After any scripted edit,
   confirm the change landed (`grep -n`, plus `grep -n "\\\\'"` for a stray `\'`) before you render.

### Model-driven pages: write the data in, then take it out

Read [references/model-driven-pages.md](references/model-driven-pages.md) when question 4 was
answered *model-driven*, when moving a page's data into its controller, or when the page has a
`<charts>`. In short: literal data first, settle the layout in Step 5, then move the data into the
controller and re-render with `--run-controllers` — except a chart, whose data is in the controller
from the first render, and an existing page whose controller already compiles, which has nothing to
extract.

### Layout & Component Patterns

- Structure: [template](assets/template.zul), [MVC](assets/mvc-sample.zul),
  [MVVM](assets/mvvm-pattern-structure.zul)
- Sizing & layouts: [flexible sizing](assets/flexible-sizing.zul),
  [borderlayout](assets/borderlayout-example.zul)
- MVVM patterns: [form with validation](assets/form-validation-mvvm.zul),
  [data grid with selection](assets/data-grid-selection-mvvm.zul),
  [master-detail](assets/master-detail-mvvm.zul), [dialog/popup](assets/dialog-popup-mvvm.zul)

---

## Step 3: Validate Generated ZUL

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```

It reads the target ZK version from the nearest `pom.xml`/`build.gradle` and prints
`ZK version: 10.3.0 (from …/pom.xml)`. Pass `--zk-version` only when that line is wrong (a version
inherited from a parent pom or a BOM) or says it fell back to the default `10`.

| Layer | Checks | Result |
|---|---|---|
| 1 | XML well-formedness; multi-root fragments are auto-wrapped in `<zk>` | fail |
| 2 | XSD schema for the target version. A `Missing child element(s)` on `<tree>`/`<listbox>`/`<grid>` carries a `Hint:` with the workaround for a known false positive | fail |
| 3 | attribute placement (e.g. `iconSclass` on `textbox`) | fail |
| 4 | version compatibility: removed/deprecated API, and API gated by version (e.g. dropped `<fragment>`, ZK 10's `accept`/`responsive`) | fail |
| 5 | static `style="..."` that belongs in a class — treat each line as a defect, not noise | advisory |
| 6 | runtime semantics: markup that throws while the page is built, e.g. a literal `selectedIndex` | fail |
| 7 | controller cross-check — only with `--controller` (Step 4) | fail / advisory |
| 8 | ZK 11+: `z-*` utility names missing from the manifest; a `z-vstack-*` with a hideable child | advisory |
| 9 | authoring rules: icon class on `<label>`, duplicate id in one ID space, literal rows beside a `model` (fail); a binding with no `viewModel`, two patterns, several `<style>`s, native `<table>`/`<select>` (advisory) | fail / advisory |

No layer compiles a binding expression: a stray `\'`, the `=` of `!=`/`>=` read as a named argument, or a
`@command` on a value attribute passes all nine. The preview's `BINDINGS:` block (Step 5) catches them.

When Layer 6, 7 or 9 reports something, or to judge how far a silent one can be trusted, read
[references/validation-layers.md](references/validation-layers.md); it also covers *Running without
uv* (Layers 2–3 need `lxml`, which `uv run` provisions).

**Pass `--dev` on runs made while developing or testing the skill itself** — it skips the anonymous
usage ping; see *Usage tracking* in [references/validation-layers.md](references/validation-layers.md).

**Asked only to validate:** report the failing layers, quote the lines the script names, say what
each means — then stop.

**Beyond the layers**, judgment remains: prefer `hflex`/`vflex` over fixed dimensions, and give
inputs meaningful labels and tooltips.

---

## Step 4: Generate Controller Class

ViewModel for MVVM, Composer for MVC, following
[references/controller-guidelines.md](references/controller-guidelines.md) and the templates
[assets/MyComposer.java](assets/MyComposer.java) / [assets/MyViewModel.java](assets/MyViewModel.java).
For Kanban boards, dashboards and complete examples see
[references/use-case-guidelines.md](references/use-case-guidelines.md).

**Generate it for a static-data page too.** The page will still have to *do* something, and how a
Composer wires a component and listens for its event, or how a ViewModel declares a `@Command` and
the ZUL invokes it, is the ZK-specific part a developer cannot guess. Include at least one working
handler on something the page really has — the Save button, the row selection, the search box.

**Behaviour now, data later.** On a model-driven page the data stays in the markup until Step 5 has
settled the layout — no `setModel()`, no getter backing a bound `model` yet — except a chart's. See
*Step 4 on a model-driven page* in [references/model-driven-pages.md](references/model-driven-pages.md).

**Cross-check the wiring against the ZUL before you finish** — Layer 7:

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul> --controller <path-to-controller>
```

It reports what nothing else in this workflow can see: a `@Wire` field typed as a different
component than the id it names, or naming an id no component declares (both leave the field null:
`NullPointerException` on first use), an `@command('x')` the ViewModel has no command for, a
`doAfterCompose` that never calls `super`, and a controller with no handler at all. **A silent
Layer 7 is not a guarantee of correct wiring.**

**Then confirm it on the rendered page**: add `--listeners` in Step 5 to list what every component's
events reach, with the ones that can never run first. See *Event listeners* in
[references/preview-guidelines.md](references/preview-guidelines.md).

---

## Step 5: Preview & Self-Review

Render the page to an image, **look at it**, and check it against the Step 1 answers. Steps 2–4 only
ever see markup; this is the only step that sees the page.

```bash
uv run <skill-base-dir>/scripts/preview-zul.py src/main/webapp/index.zul
```

**Asked only for a preview**, there are no Step 1 answers: judge the render against the page's own
markup and what the user said they expected, describe what you see, and report the image path.

**The image goes in the current working directory** (`index.zul` → `./index-preview.png`; the
`SCREENSHOT:` line has the exact path). Leave it there: it is the workflow's one visual artifact, the
thing the user opens, and re-renders overwrite it so the path stays valid. Pass `--out` only when the
user names a destination or a CI/corpus job collects images.

**`--run-controllers`** — pass it when this session wrote the page's controller: real bound values,
model rows and composer output make the render judgeable, and it is the render that checks an
extraction. **Never pass it for a controller you did not write: it executes arbitrary project code.**
Build first (`mvn compile` / `gradle classes`); the script warns about missing or stale classes.
Details, including `--controller-timeout`: *Running controllers* in
[references/preview-guidelines.md](references/preview-guidelines.md).

**Viewport** — default 1280x900; set it with `--width W --height H` (there is no `--size`), and
`SIZE:` reports the one used. Against a mockup, a page meant to scroll or a `vflex`
shell, see *Choosing the viewport* in [references/preview-guidelines.md](references/preview-guidelines.md).

**Requires Java 17+ and Chrome or Edge.** The first run downloads and verifies the render helper
(~500 KB) into `~/.cache/zul-writer/`. Then **read the PNG** with your image tool; if the user gave a
mockup, re-read it and compare the two side by side.

**Read the whole report; never pipe it through `tail`, `grep` or `head`.** An empty `grep` is also what
a failed render prints, so it cannot mean "no findings", and `tail` drops `STATUS:` and `CONTROLLERS:`.
The `SUMMARY:` line under `STATUS:` counts every finding block; any count above zero means read that
block, and the full report is also saved as `<png name>.report.txt` beside the PNG.

### When there is no preview

Exit **2** with a `PREVIEW_SKIPPED:` line **is not a defect in the ZUL**. Report it in one line and
finish normally; never describe a screenshot you did not see. For the one allowed retry and each
reason's remedy, read *`PREVIEW_SKIPPED:` reasons* in
[references/preview-guidelines.md](references/preview-guidelines.md).

### Read the `CONTROLLERS:` line first — the judging rules invert on it

| Line | What the image is | How to read it |
|---|---|---|
| `CONTROLLERS: executed` | controllers ran: real values, rows and composer output | a blank bound field **is** a defect |
| `CONTROLLERS: skipped (isolated)` | the default: no Composer, no ViewModel | dimmed expression text and placeholder rows are correct |
| `CONTROLLERS: failed → isolated` | controllers failed; the isolated render was served | read it as isolated; the failure is a *What to fix* item |

### The other output blocks

Each is omitted when it has nothing to report. Read them **before** the PNG: a browser measured
them, so they are facts. Locators use the ZUL id (`label#total`) or a distinguishing attribute
(`a[label="Settings"]`) or style class — never a generated id.

| Block | What it says | How to act |
|---|---|---|
| `BINDINGS:` | ZK's own check of every binding annotation on the page, templates included, one `!` line per problem with its line; printed on every rendered page (a count, `nothing to check`, or why it was skipped) | each `!` is a defect the image cannot show — fix it first; see *Binding check* in [references/preview-guidelines.md](references/preview-guidelines.md) |
| `LAYOUT:` | measured defects, one per line `rule \| locator \| measurement`; covers the whole document, also below the fold; never changes the exit code | fix these first — see the paragraph below the table |
| `STATE:` | each `groupbox`/`nav`/`detail`/`treeitem` with children, `open` or `closed` | compare against the design line by line; a mismatch is fixed with `open` only; if nothing says which state is wanted, leave it and say so |
| `WARNINGS:` | missing assets, `console error/warning:`, **`ZK client error:`** | a client error means the page did not come up even with `STATUS: ok` — often a pale red `N Errors` panel in the PNG. First paint only, so empty is not proof |
| `HIDDEN:` | components hidden at first paint, with their `visible` expression | a state this image never reached — see *Other states* |
| `DISABLED:` / `EMPTY:` | disabled actions; grids/listboxes/trees with no rows and their `emptyMessage` | not a defect by itself — read *Disabled and empty* in [references/preview-guidelines.md](references/preview-guidelines.md) |
| `NEXT:` | after a `--run-controllers` render with something hidden or empty: the states this image never reached | render them before you judge the page — see *Other states* |

**When `LAYOUT:` has findings**, look each rule up in the table under *Layout findings* in
[references/preview-guidelines.md](references/preview-guidelines.md) for what it means and its fix.
Trust `icon-not-rendered` over a theory about webfonts.

Under `CONTROLLERS: skipped (isolated)`, check a `clipped-text` on placeholder text against a
`--run-controllers` render before widening a column. Per-rule details, `STATE:` and `WARNINGS:`
internals, and `--report json` for CI jobs are in [references/preview-guidelines.md](references/preview-guidelines.md).

### What to fix

Judge **structure**, not pixels and not data. Fix only these:

- **An error page** (exit 1 with `PHASE`, `MESSAGE`, `LOCATION`) — a real ZUL bug at that location.
- **"Unknown component `<x>`"** — a typo, or a missing add-on jar; ask rather than delete it.
- **Missing or extra sections**, **wrong region placement** (sidebar under the content, tab content
  outside its `<tabpanel>`), **wrong component choice** (a table rendered as a stack of labels).
- **Broken layout** — clipping, overflow, a collapsed region, overlap, a flex that did not take.
  Fix the `LAYOUT:` findings first, before anything judged by eye. A defect rule is not yours to
  waive with a reason ("the tree has its own scroll bar" — on a Mac, and in the image, no scrollbar
  shows until the user scrolls); fix it, or list it as an open defect in your final report. Only
  `below-fold`, `flat-buttons` and `empty-fill` are prompts you may keep with a stated reason (not a
  `below-fold` main action "cut by the fold", which is a defect) — for
  `empty-fill` only when the empty area is meant (a drop zone, a fixed canvas); otherwise drop the
  box's `height`/`vflex` so it sizes to its content, or use `rows="N"` for a list.
- **Raw unstyled HTML** where a ZK component was intended.
- **A missing asset in `WARNINGS`** — check the path, then the `DOCROOT:` line; a `~./` URL means a
  jar is missing, so ask about the dependency.
- **A `ZK client error:` naming an unknown widget or failed mount** — an add-on's client JS is
  missing; check the 404s and classpath and ask. Never rewrite working markup for it.
- **A `STATE:` line that disagrees with the design**, fixed with `open` only.
- **`CONTROLLERS: failed → isolated`** — `WARNINGS` names the failing class and cause. The defect is
  in the **controller** or the build: fix it there or report it, never hard-code values into the ZUL.
- **An unexplained `DISABLED:`/`EMPTY:` line**, and anything in *What no measurement covers*.

### When the image shows a defect but not its cause

Re-rendering gives the same PNG. **Probe instead**: `--probe '<css-selector>'` (a ZUL id is written
`$id`, never `#id`) or `--dump-dom` — see *Probing the rendered DOM* in
[references/preview-guidelines.md](references/preview-guidelines.md).

### What you cannot judge from this image

First paint only. Under `skipped (isolated)` or `failed → isolated`, these are the renderer behaving
correctly — do not "fix" them, report them, or re-render for them:

- **Bound values as dimmed expression text** (`vm.customer`) and **placeholder rows** in a
  model-bound grid/listbox/tree — the controller never ran. (This is why a model-driven page starts
  with literal data.)
- **A missing section where `<include>` has a bound `src`** — not placeholdered: a constant
  (`src="@load('~./page.zul')"`) is included for real, but `src="@load(vm.page)"` contributes
  nothing, a silent gap. Hard-coding `src` breaks the real page.
- **Anything a Composer or ViewModel would populate** — defaults, initial selections, computed or
  i18n labels.

Under `CONTROLLERS: executed` those four become real output, so a blank field, an empty table or a
missing section **is a defect** — in the controller if it never supplied the value, in the ZUL if the
binding names the wrong property. When the launcher also keeps that page live (launcher 2.1.0+;
`CLICKS:` rows read `ok (server)`), `--click` and `--type` run the Composer's or ViewModel's real
handlers, so the image shows the state after them. Otherwise you cannot judge:

- **Anything needing a server round-trip** — server event handlers (a click row reads
  `server event … not shown`), paging, sorting, on-demand data, a window opened by an event.
  Client-side `w:` handlers and top-level `<zscript>` do run, and client-side openings are reachable
  with `--click`.

In every mode you cannot judge:

- **Theme colours and spacing** when the theme jar is not a dependency; **exact spacing, fonts,
  sub-pixel alignment, near-miss colours**; **mockup data values** — compare shape, not values.
- **In a `--full-page` capture, the image height and where a `position: fixed` element sits** —
  both refer to the `SIZE:` viewport.

### Other states

**List the states the requirements describe** — after a selection, after a step change, after a
rejected input, the largest record, a list at its longest, an empty result — plus every `NEXT:` line
and every `HIDDEN:` region the request expects to be seen. **Render each one before you stop**; defects
hide in the states the first paint never reached. On a live render, reach each state the way a user
would: `--click '$id'` and `--type '$id=text'`, repeated in order (select a row, filter, submit an
input the page must reject), with `--select '$assignee=Alice Wong'` for a dropdown and
`--drag 'text=SD-1001=>text=In Progress'` for drag and drop — no state the user can reach is out of
the preview's reach on a live render. Write a locator the way you read the `.zul` — `$id`,
`$id > row:nth-child(2) button`, `radio[label="Escalated"]`, or `text=Escalated`; for `--type` and
`--select` the label works too (`--select 'text=Status=Resolved'` chooses from the control under the
label "Status"); a `no match` row ends with `try: …` locators to retry with, and the step that shows a widget must come
before the step that clicks it. `ok (server)` means the handler ran, not that the page kept the value:
a type row reading `value changed` (the field came back empty or different) or `rejected` is the
state to fix or report. Otherwise preselect in the controller's init for a diagnosis render, then
put it back. Client-side openings (tab, popup, dropdown): `--click`.
Details: *Rendering the other states* in
[references/preview-guidelines.md](references/preview-guidelines.md). These are diagnosis renders, not
fix rounds. **Unchecked** is only for a state the preview cannot reach (a file upload, server push,
an isolated render); a state a user reaches by clicking, typing, choosing or dragging is rendered
before you stop — "I did not click it" is not a reason. Then read the renders against *What no
measurement covers* item by item.

### What no measurement covers

Read the renders once more for these before you stop:

- A "nothing yet" value must not look like success — no green `0.00` before anything happened.
  Likewise an empty list before the first search says what to do (`emptyMessage` set from the
  state), not "No results" — that is the answer to a search that ran.
- A chart names its unit and granularity (day, week, month; currency) on an axis or in its title,
  and each point covers the period its label names.
- A pick-one list shows that rows can be picked and which one is: `checkmark="true"` on the listbox
  (a radio per row). The theme's selected-row tint alone reads like hover — in two judged runs both
  reviewers missed the chosen row of a plain listbox.
- Changing an upper choice that would discard the user's input asks first, or keeps the input.
- Informational text is not in the error colour. A colour that carries meaning follows each value's
  own state (a usage bar turns warning or critical past its threshold), and a colour the page's legend
  defines (red = shortage) is not reused for anything else. Colours that encode a category get a
  legend; with no meaning to carry, use one neutral colour — red and pink read as errors.
- One outcome gets one message, not a notification plus an inline line repeating it.

These are usability defects, not pixel matching against a mockup: the rule is still *structure, not pixels*.
Each item is the default behaviour, not an open design question: when the request is silent, build
what the item says (clear or reveal a hidden selection, make counts follow the filter) instead of
picking another behaviour and asking the user to confirm it.

The preview measures part of this list — `cut-rows`, `cell-ellipsis`, `empty-fill`, `small-target`, `popup-covers`, `feedback-far` and `flat-buttons` in `LAYOUT:`, and a main action below the first screen as `below-fold`
(rule table in [references/preview-guidelines.md](references/preview-guidelines.md)); the rest is yours
to read from the renders.

- **Button hierarchy**: one primary action per view; secondary and destructive actions look different,
  never every button in the primary style. A `flat-buttons` line means those buttons are all in the
  primary style — with no main action among them, they all take a variant. On ZK 11 use the theme's button variants
  (*Button variants* in [references/styling.md](references/styling.md)); before 11, an `sclass` of yours.
  `Messagebox` draws every button alike, so a confirmation whose choices include a destructive one
  is your own modal `<window>` with the variants, the safe choice as the primary.
- **Sample data agrees with itself**: a total, KPI or chart equals the rows or series it summarises,
  in every period or view the page can switch to. A judge reads a contradiction as a wrong page.
  Counts and totals shown beside a filter follow the filter, or say plainly that they cover all rows.
- **Every input has a visible label**; a placeholder is a hint, never the only label (it vanishes
  on typing).
- **Read-only values** use `readonly`, not `disabled` — a disabled input reads as faint grey. A record
  that became final (posted, submitted, approved) locks every field the same way: a `readonly`
  textbox still looks editable, so either show the values as text (labels in place of the inputs) or
  give every locked field one look — not greyed dropdowns beside dark-bordered textboxes, which
  judges flagged after submit on three pages.
- **A child row's text starts right of its parent's text** in a tree or grouped table (country under
  region), not merely right of the parent's arrow; the indent is what shows the level.
- **Column widths follow content**: no name column truncated while others have slack (`hflex` weights);
  numbers right-aligned (`align="right"` on the `<column>`/`<listheader>`). A figure that grows with
  the user's input (a total, a count) has room for at least one more digit than the sample shows.
- **Scroll areas**: a fixed height must not cut a row in half with no cue, a list must not be so
  short it shows one or two rows, and a panel or tab panel must not keep a fixed height that leaves
  a large empty area under short content (`vflex`, or no height). To fit the first screen, shrink
  or move secondary sections — never cut a list down until its rows drop out of sight unnoticed.
- **First screen** (1366×768): the primary action and the key content are visible without scrolling.
- **Notifications** do not cover the data or control the user needs next (`Clients.showNotification`
  takes a reference component and a position); a success outcome gives feedback, in a success style.
- **Messages follow the state**: a guidance, status or error message — and a panel title or a live
  value such as a timer — is replaced, cleared or marked as stopped as soon as the state it describes
  changes — an error disappears once the input is corrected — and the
  outcome of an action appears next to the control that triggered it, not in a distant line
  (`feedback-far` reports one that is out of view or over 200 px from it).
- **An irreversible action names its target**: the record it will apply to (account, document,
  recipient) is visible next to the button that posts, pays or approves.
- **Prevent, then explain**: when the page already knows a limit, offer only the choices that fit it;
  a rejection says what it conflicts with and what would work. One word keeps one meaning on a page
  (not "Cancel" for both closing a dialog and deleting a record).
- **Validation errors** appear at the field with a worded message that names the rule the input
  broke — one message per rule (`constraint="no negative: Count cannot be negative"`), not one text
  for every failure (`constraint`, `Clients.wrongValue`),
  not as framework default text or a distant banner, and the message does not cover the values the
  user needs to correct the input (the reference figure in the same row). A notification opens
  where nothing is either: beside its control (`Clients.showNotification(msg, type, ref,
  "start_center", ms)`) or as an inline label, not on the next button or row. The field in error is
  marked too (a `constraint` turns its border red; a message in a label needs an error `sclass` on
  the input), and a required field is marked before the first submit.
- **Figures in a column line up**: amounts and times use `font-variant-numeric: tabular-nums`,
  amounts align right in the cell and in their input (`style="text-align:right"`) under a
  right-aligned header, and a time from more than one place names its time zone.
- **Clickable items** (rows, links, cards, empty slots) look clickable before the pointer reaches
  them — a chevron on a row that opens details, a "+" or "Book" hint in a free slot, link styling;
  a cursor or a hover tint alone is found only by trial, and judges of the static render flagged it
  on three pages. A small
  control (toggle, icon button) is at least 24×24 px and does not overlap another click target.
- **The selection stays findable**: when a collapse, filter or page change hides the selected item,
  show where it is (expand to it, mark its collapsed parent) or clear the selection and its details.

### How many rounds

A round is: render, read, list defects from *What to fix*, fix them, re-run Step 3. **Every pass ends
on a render of the final markup whose image you read** — the last edit is never the last action. The
final report claims only what that last image shows; anything else is *unchecked*.

- **Fix one defect at most twice.** Two edits that changed nothing mean your theory of the cause is
  wrong; a third edit changes working markup. Diagnose instead, or report it.
- **Keep going while the list shrinks.** A round earns the next by closing at least one defect and
  introducing none; `LAYOUT: N findings` counts the measured half for you.
- **At most four fix rounds per pass** (Pass 1 and Pass 2 each get four). Reaching four is itself a
  finding — say so.
- **Diagnosis is not a round.** Renders, `--probe` and `--dump-dom` that work out *why* change
  nothing and are uncapped; stop when the next render would tell you nothing the last one did not.
- **Fix only whole defects from the list.** When it is empty, or holds only *What you cannot judge*
  items, the page is good enough: every Step 1 requirement visibly present, in the right region and
  kind of component, nothing clipped or overlapping. Say so in one line and stop.
- **The post-extraction `--run-controllers` render is not a fix round**; anything it finds belongs to
  Pass 2's budget, and its cause is the extraction.
- **Never edit the ZUL for a cosmetic difference alone.**
- **If a round left the page worse, revert that edit and stop.**
- **Report** the fix rounds spent, every defect still open with what you tried, and the final image
  path.

Classpath resolution, docroot rules and every `PREVIEW_SKIPPED` reason:
[references/preview-guidelines.md](references/preview-guidelines.md).
