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
  version: "3.3.0"
---
# ZUL Writer

## Workflow Overview

This skill creates well-structured zul pages through a 5-step process:

1. **Clarify Requirements** - Gather page purpose, pattern, and layout needs
2. **Generate ZUL** - Create the ZUL file based on requirements
3. **Validate ZUL** - Verify correctness of the generated ZUL
4. **Generate Controller Class** - Create the corresponding Java class (ViewModel or Composer)
5. **Preview & Self-Review** - Render the page to an image and check it against the requirements

**Alternative entry**: When user provides a UI image (screenshot/mockup), perform the **Visual Analysis** below first, then proceed to the 5-step process.

### Run only the steps the request needs

The five steps are entry points, not a chain. A page built from nothing needs all of them; most
other requests need one or two. Someone who hands you a finished `.zul` and asks what it looks like
wants Step 5 and nothing else — interviewing them about MVC vs MVVM, or "improving" their markup on
the way past, answers a question they did not ask and costs them a page they were happy with.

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
| "Build a page for this ViewModel/Composer we already have" | 1 → 5, but there is nothing to extract — see *Model-driven pages* in Step 2 |

**A model-driven page runs Step 5 twice, and the second time is not a fix round.** The numbered
steps are the order for a page whose data is still in the markup; once Step 5 has settled the
layout, the extraction pass in Step 2 moves that data into the controller and one more
`--run-controllers` render checks it. So the shape is 1 → 5, then back to 2 → 4 → 5 once. That last
loop is easy to forget precisely because it runs backwards through the numbers.

**"Why does this look wrong?" is a diagnosis request, not a validation one.** The two rows sit
together because they are so easy to confuse: *why won't this page parse* and *why is this icon a
blank box* read alike, and Step 3 answers only the first. `<label sclass="z-icon-bell"/>` is valid
ZUL — the validator passes it and reports the page clean, which is precisely how a real defect
gets closed as "no problem found". A page that renders wrong while validating clean is the case
Step 3 cannot see. The markup is already written; the question is what the browser did to it, and
only a render can answer that. Go to Step 5 and probe the element, so the measurement names the
cause before you touch the markup — opening with a guess costs a round and can "fix" the wrong
line convincingly. Naming the cause is the whole answer to a "why"; the edit is a separate
question, and it is the user's to ask.

The steps you skip still feed the ones you run — Step 4 needs to know whether the page is MVC or
MVVM, Step 5 needs something to judge the render against. Read those out of the file and the user's
message rather than restarting Step 1: an existing `.zul` already states its pattern, its layout and
its ZK version far more reliably than an interview would. `inspect-project.py <page.zul>` (Step 1)
prints the page's pattern, its controllers and where their source and compiled class are. Ask only
what you genuinely cannot infer.

**Called in for one step, report rather than rewrite.** Validating or rendering a page you did not
write surfaces things nobody asked you to change. Say what you found, then make only the edit that
was requested — or wait to be told to fix the rest. The exception is the defect that blocks the step
itself: a page that will not parse cannot be rendered, so name it and offer the fix.

---

## Visual Analysis (for Images/Mockups)

When a UI screenshot or mockup image is provided, perform this analysis **before** starting the 5-step workflow:

1. **Visual Breakdown**: Identify all UI elements (layout, inputs, buttons, tables, navigation).
2. **Component & Layout Strategy**: Plan the ZK component mapping (refer to [references/ui-to-component-mapping.md](references/ui-to-component-mapping.md)) and determine the overall layout (e.g., `<borderlayout>`, nested `<vlayout>`).
3. **Tab Content Scope**: If tabs are present, determine content boundaries. Items switching with tabs must go INSIDE `<tabpanel>`. See [assets/content-tabbox.zul](assets/content-tabbox.zul).
4. **Identify Custom Styling**: Mark areas that require fallback HTML elements or custom CSS.

**Transition**: Use these findings to inform **Step 1: Clarify User Requirements** and eventually **Step 2: Generate ZUL File**.


---

## Step 1: Clarify User Requirements

Ask targeted questions to understand needs. If starting from an image, use the results of the **Visual Analysis** to inform these questions.

Ask only what is still open. The request, the project and any existing file answer several of these
already — a version in `pom.xml`, a pattern visible in the markup you were pointed at, a layout
described in the prompt — and re-asking those reads as though you did not look.

**Read the project first, with a script rather than by opening files:**

```bash
uv run <skill-base-dir>/scripts/inspect-project.py <project-root | page.zul>
```

It prints one `KEY: value` line per fact — `ZK_VERSION`, `ZK_EDITION` (ce/pe/ee), `ZKCHARTS`,
`THEME`, `DENSITY`, `WEBAPP`, the project's `PATTERN` and the `USE` it implies — and, given a
`.zul`, `PAGE_PATTERN` and each `CONTROLLER` with its `SOURCE` and `CLASS` (marked `STALE` when the
source is newer than the compiled class). Questions 1, 3, 6 and 7 below start from these lines.

Sometimes there is nobody to ask — a scripted run, a batch job, a user who has gone quiet. That is
not a reason to stop, and it is not a licence to invent an answer either: see *When there is no one
to ask* after the questions.

### Questions to Ask

#### 1. ZK Version
Take it from the `ZK_VERSION:` line. If that line says it fell back to the default, ask:
- 9 or before
- 10.x
- 11.x

**ZK 11 or later: fetch the utility-class list now.** Marble's `z-*` utility classes differ between
ZK versions, so the skill carries no copy; this copies the list out of the project's zul jar:

```bash
uv run <skill-base-dir>/scripts/extract-utility-classes.py --project <project-root> [--zk-version <detected-version>]
```

Then read [references/marble-utility-classes.md](references/marble-utility-classes.md) for what it
prints and how Step 2 uses the list.

#### 2. Page Purpose
- Data entry form
- Data list/grid display
- Dashboard with multiple sections
- Dialog/popup window
- Master-detail view
- Search and results page
- Other: [specify]

#### 3. MVC or MVVM Pattern
Present both options with equal weight — do NOT mark either as "(Recommended)":
- **MVVM**: ViewModel-based with `@bind`/`@command` data binding — testable, requires more ZK familiarity
- **MVC**: Composer-based with `apply` and wired components — straightforward, beginner-friendly

The line between them is exact, so there is never a page you cannot classify: **MVC applies a
Composer** (`apply="com.foo.MyComposer"`), **MVVM sets a ViewModel and uses binding syntax**
(`viewModel="@id('vm') @init('com.foo.MyVM')"` plus `@load`/`@bind`/`@command`). Either one is a
controller, and it governs the component it is set on **and every descendant of it**.

**Write one pattern per page.** ZK permits mixing them and some projects do, but a mixed page has no
single answer to "where does this value come from", which is the question both the extraction pass
and the Step 5 self-review depend on. If the user asks for both, ask which one the page's data
should follow.

If this question goes unanswered, see *When there is no one to ask* below — it is the one question
where the project's existing pages get a say before the default does.

#### 4. Static Data or Model-Driven

Ask this as its own question. It is independent of MVC/MVVM — that choice decides where *behaviour*
lives, this one decides where *data* lives — and it changes the order the work happens in:

- **Static data**: the text and rows are written in the ZUL — `<label value="Acme Corp"/>`, and rows
  spelled out as `<row>` in a grid, `<listitem>` in a listbox, `<treeitem>` in a tree. Right for a
  layout, a mockup, a demo, anything whose content is fixed.
- **Model-driven**: the controller supplies them — a Composer calling `setModel()` on a component it
  wired, or a ViewModel the page reads through `@load`/`@bind` and a bound `model`. Right for
  anything backed by real data.

**A component gets its rows from one of these, never both.** Setting a model discards the rows
written in the markup, silently, so literal rows left beside a model are markup that displays
nothing at all.

Either answer still gets a controller in Step 4. Model-driven pages are additionally built in two
passes — see *Model-driven pages* in Step 2.

#### 5. Layout Requirements
- Borderlayout (north/south/east/west/center)
- Vertical layout (vlayout)
- Horizontal layout (hlayout)
- Grid-based layout
- Tabbed layout (tabbox)
- Combined layouts

#### 6. ZK Charts (only when charts are needed)

If the ZUL page requires a `<charts>` component, read the `ZKCHARTS:` line and follow [references/charts-guidelines.md](references/charts-guidelines.md) before generating any chart code.

#### 7. Theme and Data Density

The `THEME:` and `DENSITY:` lines say what the project already uses. If a page is designed to show a
high density of data and `DENSITY:` is not already `compact`, suggest a compact density to the user:

- **ZK 11+ (Marble):** compact density — the library property `org.zkoss.theme.marble.density` set to
  `compact` in `zk.xml` for the whole application. It tightens control heights, row heights and cell
  padding without switching themes.
- **ZK 10 and earlier:** the free theme `iceblue_c`, a compact theme with smaller padding, margin, and
  font-size.

### When there is no one to ask

A scripted run, a batch job or a user who has gone quiet is not a reason to stop, and not a licence
to invent answers either: every question above has a stated default, and question 3 first checks
what the project's existing pages already do. Read
[references/unattended-defaults.md](references/unattended-defaults.md) for the defaults table and
the `detect-pattern.py` scan. **Name every default you used, in the final report.**

---

## Step 2: Generate a ZUL File

### Generation Guidelines

When generating the ZUL file, follow these technical guidelines:

1. **Map UI Elements**: Consult [references/ui-to-component-mapping.md](references/ui-to-component-mapping.md) to choose the correct ZK components. 
   - Prioritize ZK components over native HTML.
   - Use layout components like `<borderlayout>`, `<vlayout>`, and `<hlayout>` effectively.
2. **Style through classes, not through `style` attributes**:
   - **Order of preference, top first:** the component's own attributes for size and layout
     (`hflex`, `vflex`, `width`, `spacing`) → on ZK 11+, a Marble utility class for spacing, layout,
     text and colour → a prefixed page class in the `<style>` block → an inline `style` only for a
     value that exists at runtime. The rules below explain each step.
   - Put the page's CSS in one `<style>` element near the top of the file — **not** the `<?style ?>`
     processing instruction — and attach it with `sclass` on ZK components (`class` on native `n:`
     elements). Name each class for what the thing *is* (`sclass="stat-card"`), and give the page's
     classes a short prefix of their own so they cannot collide with ZK's `z-` classes or with
     another page's CSS.
   - **Why this is not just taste.** A `style` attribute is rendered onto the widget's own element,
     where it outranks every rule any stylesheet can write: the page stops being themeable, CSS
     written later silently loses to it, and no `:hover`, `:focus` or `@media` rule can ever reach
     it. Declarations pasted onto a dozen components also drift into a dozen near-identical values,
     where one class is edited once and every instance follows.
   - **When a class looks like it "doesn't work", the theme is out-specifying it** — `.z-button` is
     more specific than `.my-btn`, so the theme wins. Qualify the selector
     (`.my-page button.my-btn { … }`) rather than reaching for `style`; that reach is exactly how a
     page ends up inline-styled all the way down.
   - **Size and spacing belong to the component, not to the CSS.** `hflex`/`vflex`, `width`,
     `height`, `spacing` and `valign` are the component's own API and cooperate with ZK's layout
     engine; recreating them in CSS is how flex layouts break. Let the component own the box and the
     class own the appearance.
   - **One honest exception: a value that only exists at runtime.** A colour or width that comes from
     data (`style="@load('background-color:'.concat(tag.color))"`) cannot be a static class. Keep
     that one declaration inline and leave the rest in the class.
   - If fallback native HTML elements (e.g. `<n:div>`) are used, include the CSS they need in that
     same `<style>` block.
   - **ZK 11+: reach for a Marble utility class before writing a class of your own** for spacing,
     layout, gaps, text and colour. Take names only from the manifest Step 1 printed, and read
     [references/marble-utility-classes.md](references/marble-utility-classes.md) before using
     them: a misremembered name styles nothing, and the page renders without complaint.
3. **Ask the schema before you write — it is bundled, exact, and free**:

   Before writing a component you have not used before, or putting an attribute on a component you
   have not put it on before, ask:

   ```bash
   uv run <skill-base-dir>/scripts/validate-zul.py --describe <component> [--attr <name>] --zk-version <detected-version>
   ```

   ```bash
   # Does <charts> take sclass?  -> no: className or zclass
   uv run ~/.claude/skills/zul-writer/scripts/validate-zul.py --describe charts --attr sclass
   # Does <togglebutton> exist in ZK 10?  -> no such component
   uv run ~/.claude/skills/zul-writer/scripts/validate-zul.py --describe togglebutton
   ```

   **Do this instead of guessing between two spellings you both half-remember.** The usual failure
   here is not ignorance of how to build a grid — it is knowing three plausible spellings and
   picking a wrong one. Validation catches that afterwards, at the cost of a whole round; the same
   schema asked first answers immediately and locally. An attribute absent from the printed list is
   not accepted, however plausible it looks.

   `--zk-version` picks the schema: `zul-11.xsd` for 11+, `zul-10.xsd` otherwise. One limit to
   respect: there is no ZK 9 schema, so a ZK 9 target is answered from the 10.x one. Its absences
   are suggestive, not conclusive there, and it says so when that applies.

4. **ZK Documentation**:
   - Query the `zk-doc` MCP server (tool: `search_zk_docs`) for detailed component info if available.
   - Use [ZK Javadoc](https://www.zkoss.org/javadoc/latest/zk/) for properties and event details.
5. **Best Practices**:
   - Prefer `hflex`/`vflex` over fixed pixel widths for responsive layouts. `hflex="min"` sizes a component to fit its content — useful for a `<button>` sitting beside an `hflex="1"` field (see [assets/flexible-sizing.zul](assets/flexible-sizing.zul)).
   - Use meaningful IDs and follow the [assets/template.zul](assets/template.zul) structure.
   - **Never put `--` inside an XML comment.** XML forbids it anywhere between `<!--` and `-->`, so
     the `<!-- ---------- Left column ---------- -->` separator that is perfectly good Java style is
     a hard parse error in a ZUL. Use `=`: `<!-- ===== Left column ===== -->`.


### Model-driven pages: write the data in, then take it out

Read [references/model-driven-pages.md](references/model-driven-pages.md) when question 4 was
answered *model-driven*, when moving a page's data into its controller, or when the page has a
`<charts>`. The shape, in short:

- **Pass 1 — literal data, real shape.** Write literal values shaped like the real data and settle
  the layout in Step 5 against them. The Step 4 controller holds behaviour, not data, in this pass.
- **Pass 2 — extraction, after Step 5.** Save a copy of the Pass 1 file, move the literals into the
  controller, point the ZUL at them, **delete the literal rows** (setting a model discards them
  silently), change nothing else — `check-extraction.py <pass1> <pass2>` confirms it — then
  re-render once with `--run-controllers`. That render is not a fix round.
- **A chart has no Pass 1.** `<charts>` has no literal form, so its data goes into the controller
  from the first render.
- **An existing page whose controller already exists and compiles has nothing to extract** — render
  with `--run-controllers` from the start.

### Layout & Component Patterns

#### XML & Pattern Structures
- **Base Template**: [assets/template.zul](assets/template.zul)
- **MVC Structure**: [assets/mvc-sample.zul](assets/mvc-sample.zul)
- **MVVM Structure**: [assets/mvvm-pattern-structure.zul](assets/mvvm-pattern-structure.zul)

#### Sizing & Layouts
- **Flexible Sizing (hflex/vflex)**: [assets/flexible-sizing.zul](assets/flexible-sizing.zul)
- **Borderlayout Example**: [assets/borderlayout-example.zul](assets/borderlayout-example.zul)

#### Common MVVM Patterns
- [Form with Validation](assets/form-validation-mvvm.zul)
- [Data Grid with Selection](assets/data-grid-selection-mvvm.zul)
- [Master-Detail Pattern](assets/master-detail-mvvm.zul)
- [Dialog/Popup](assets/dialog-popup-mvvm.zul)

---

## Step 3: Validate Generated ZUL

Run validation using the script from this skill's base directory (provided as "Base directory for this skill:" in the skill context header):

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```

It reads the target ZK version from the nearest `pom.xml`/`build.gradle` and prints the line
`ZK version: 10.3.0 (from …/pom.xml)`. Pass `--zk-version` only when that line is wrong — a version
inherited from a parent pom or a BOM — or says it fell back to the default `10`.
- Layer 1: XML well-formedness (no dependencies). Multi-root fragments are auto-wrapped in `<zk>` before validating.
- Layer 2: XSD schema validation (requires `lxml`) against the bundled schema for `--zk-version` (`zul-11.xsd` for 11+, `zul-10.xsd` otherwise). A `Missing child element(s)` on `<tree>`/`<listbox>`/`<grid>` carries a `Hint:` with the one-element workaround for the schema's known false positive.
- Layer 3: Attribute placement check (requires `lxml`) - catches misplaced attributes (e.g. `iconSclass` on `textbox`)
- Layer 5: inline-style advisory — lists static `style="..."` attributes that belong in a `<style>`
  class attached with `sclass`. It reports and never fails the run, so treat each line as a defect
  to fix rather than noise to pass over; a data-driven `style="@load(...)"` is skipped on purpose.
- Layer 4: version compatibility checks for the target ZK version — removed/deprecated API for all targets, plus ZK-10-only API (e.g. dropped `<fragment>`, or new `accept`/`responsive` attributes) gated by the target version.
- Layer 6: runtime semantics — markup that passes every static check and still throws while the page
  is being built. Today that is a literal `selectedIndex` (`<combobox selectedIndex="0"/>` dies with
  `Out of bound: 0 while size=0`). When it fires, read
  [references/validation-layers.md](references/validation-layers.md): which components it covers,
  why `-1` is not a safe escape, and what to write instead.
- Layer 7: controller cross-check — **only runs when you pass `--controller`** (see Step 4).
- Layer 8: Marble utility classes — **ZK 11+ only, advisory**. Lists `z-*` names in `sclass`/`class`
  the manifest does not contain, so they style nothing, and a `z-vstack-*` container with a child
  that can be hidden. Extracts the manifest itself when Step 1 did not; see
  [references/marble-utility-classes.md](references/marble-utility-classes.md).
- Layer 9: authoring rules. **Fails** on markup certain to break — an icon class on `<label>`, an id
  used twice in one ID space, literal rows beside a `model`. **Advises** on conventions — a binding
  with no `viewModel` above it, two patterns on one page, more than one `<style>`, `<?style ?>`,
  native `<table>`/`<select>`. Each line names its fix; see
  [references/validation-layers.md](references/validation-layers.md).

### Prerequisites
Layer 2 and 3 require `lxml`, which `uv run` provisions automatically. Without `uv`, see *Running
without uv* in [references/validation-layers.md](references/validation-layers.md).

### Usage Tracking
Running this script also fires an anonymous, aggregate usage ping (skill name + version only, no identifier) on a background thread — it never delays or blocks validation. Opt out with `DO_NOT_TRACK=1` or `TRACK_URL=""`, or per-run with `--dev` — which is what runs made while developing or testing the skill itself should pass, so they are not counted as usage.

### Asked only to validate

Report the layers that failed, quote the lines the script names, and say what each one means — then
stop. A validation request is a request to be told what is wrong; edit the file when the user asks
for the fix, or when fixing it is the task you were already on.

### Post-Validation Checklist

Pattern consistency, unique ids, literal rows beside a model and inline styles are checked by
Layers 5 and 9 — fix what they print. What is left needs judgment:

- Prefer `hflex`/`vflex` over fixed dimensions
- Include meaningful labels and tooltips for accessibility


## Step 4: Generate Controller Class

Generate the corresponding Java controller class (ViewModel or Composer) for the ZUL page. 

**Generate it for a static-data page too.** The values may be fixed, but the page will still have to
*do* something, and what a developer needs from you is the shape of that attachment: how a Composer
wires a component and listens for its event, how a ViewModel declares a `@Command` and what the ZUL
writes to invoke it. Leaving it out withholds the one part that is ZK-specific and hard to guess. So
include at least one working handler on something the page really has — the Save button, the row
selection, the search box — acting on the values already in the markup. Layer 7 flags a controller
that has none.

**Behaviour now, data later.** What you write here is the page's *behaviour*. On a model-driven page
the data stays in the markup until Step 5 has settled the layout — no `setModel()`, no getter backing
a bound `model` yet — except a chart's, which belongs here from the first render. See *Step 4 on a
model-driven page* in [references/model-driven-pages.md](references/model-driven-pages.md).

### Controller Generation Guidelines

1. **Pattern Consistency**: 
   - Use **ViewModel** for MVVM patterns.
   - Use **Composer** for MVC patterns.
2. **Implementation Details**: Follow the technical requirements in [references/controller-guidelines.md](references/controller-guidelines.md).
3. **Cross-check the wiring against the ZUL before you finish.** Re-run the validator with
   `--controller`, which turns on Layer 7:

   ```bash
   uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul> --controller <path-to-controller>
   ```

   It reports defects that **nothing else in this workflow can see**: a `@Wire` field whose type is
   a different component than the id it names (ZK leaves it null: `NullPointerException` on first use), one naming an id
   no component declares (`NullPointerException`), an `@command('x')` the ViewModel declares no
   command for, and a `doAfterCompose` that never calls `super`. **A silent Layer 7 is not a
   guarantee of correct wiring** — see [references/validation-layers.md](references/validation-layers.md)
   for where it deliberately stays quiet, and for its advisories on model and chart code
   (`setModel` without `setMultiple`, `Series` in a ViewModel).
4. **Then confirm it on the rendered page.** When you render in Step 5, add `--listeners`: it lists
   what every component's events actually reach, with the ones that can never run first (a
   `@Listen` selector matching nothing, a `forward` to a missing id, a `@command` with no method).
   See *Event listeners* in [references/preview-guidelines.md](references/preview-guidelines.md).

#### MVC Pattern - Composer Class
[assets/MyComposer.java](assets/MyComposer.java)

#### MVVM Pattern - ViewModel Class
[assets/MyViewModel.java](assets/MyViewModel.java)

### Complete Examples & Patterns

For complex UI patterns like Kanban Boards or Dashboards, and for complete template examples, refer to [references/use-case-guidelines.md](references/use-case-guidelines.md).

---

## Step 5: Preview & Self-Review

Render the finished page to an image, **look at it**, and check it against the requirements gathered in Step 1. Steps 2–4 only ever see markup; this is the only step that sees what the page actually looks like.

**Asked only for a preview**, there are no Step 1 answers to judge against — so judge the render
against the page's own markup and whatever the user said they expected, describe what you see, and
report the image path. The *What to fix* list below still tells you what counts as a defect worth
mentioning; it does not license editing a file the user asked you to look at rather than change.

Run the preview script from this skill's base directory (same convention as Step 3):

```bash
uv run <skill-base-dir>/scripts/preview-zul.py <path-to-zul-file>
```

Example: if the skill base directory is `~/.claude/skills/zul-writer/` and the page lives in a Maven webapp, run:
```bash
uv run ~/.claude/skills/zul-writer/scripts/preview-zul.py src/main/webapp/index.zul
```

**Where the image goes: the current working directory.** With no `--out`, the PNG is written to the
directory you are working in, named after the page — `index.zul` gives `./index-preview.png` — and
the `SCREENSHOT:` line reports the exact path. Leave it there. This image is not a scratch file: it
is the one visual artifact of the whole workflow, the thing the user opens to see whether the page
matches what they asked for, so it belongs beside their work where they can click it, keep it, or
delete it. Sending it to a temp or scratchpad directory instead hides it behind a path they would
have to be told about and cannot find again later. Re-renders overwrite the same file, so the path
stays valid across fix rounds and is still the right one to report at the end. Pass `--out` only
when the user names a destination, or when a corpus/CI job needs the images collected somewhere.

If this session wrote the page's controller, append `--run-controllers` (read the next paragraph
before you do — it executes project code):
```bash
uv run ~/.claude/skills/zul-writer/scripts/preview-zul.py --run-controllers src/main/webapp/index.zul
```

**When to pass `--run-controllers`.** Pass it when this session wrote the page's controller
(Step 4's composer or ViewModel): the sample data in it is yours, running it is what turns a
skeleton screenshot into a judgeable one, and the flag makes bound values, model-bound rows and
composer-filled labels real. It is also the render that checks an *extraction*: after moving a
page's literals into its controller (Step 2), this is what shows the page still looks like the one
you approved. Do **not** pass it for a page whose controller you did not write —
the flag **executes arbitrary project code** from the project's classpath (constructors, service
calls, whatever `doAfterCompose` does), so it is opt-in per render and never a default. If the
controller has not been compiled yet, build first (`mvn compile` / `gradle classes`); the script
warns when no compiled classes are on the classpath, and when a page's controller source is newer
than its compiled class. Add `--controller-timeout <seconds>` only if
a legitimately slow page keeps degrading (the default budget is 10 s for the whole render).

**Viewport.** The default is 1280x900, and the `SIZE:` line says which viewport the render used.
When the user supplied a mockup, pass `--width-from <mockup>` (it reads the width and undoes a
high-DPI scale); for a page meant to scroll, pass `--full-page`; for a `vflex` shell, raise
`--height` instead — `SIZE:` says when a full-page capture had nothing below the fold. See *Choosing the
viewport* in [references/preview-guidelines.md](references/preview-guidelines.md).

The script resolves the project's ZK jars (Maven, Gradle, or stock ZK when the file belongs to no project), renders the page through ZK's own engine, and writes a PNG. **Requires Java 17+ and Google Chrome or Microsoft Edge.** On first use it downloads the render helper (`zk-preview-launcher.jar`, ~500 KB), verifies its SHA-256, and caches it under `~/.cache/zul-writer/`; later runs need no network.

Then **read the PNG** with your image-reading tool and compare it against the Step 1 answers. If the user started from a screenshot or mockup, re-read that image too and compare the two side by side.

### When there is no preview

The script exits **2** and prints one line beginning `PREVIEW_SKIPPED:` — no ZK jars resolvable, no Java 17+, no browser, or the helper could not be downloaded. **This is not a defect in the ZUL.** Report it in one line — *"Skipped the rendered preview: &lt;reason&gt;"* — and finish the task normally.

Never describe a screenshot you did not see, and never let a skipped preview stand in for a passed one.

The `NEXT:` line says what would enable a preview. If that looks fixable from here, spend **one** retry on it — appending `--debug` prints the resolved classpath, every helper command line and the renderer's own output to stderr (stdout is unchanged), which is usually enough to see why. Then stop and report the skip either way.

A render that completes but warns the page never finished mounting is a slow page, not a skip: raise `--timeout` (seconds, default 120). `--browser-channel chrome|msedge|chromium` picks the browser when the default one misbehaves. The other environment flags (`--classpath`, `--webapp`, `--project`, `--java`, `--launcher-jar`, `--refresh`) are paired with the skip reason they fix in [references/preview-guidelines.md](references/preview-guidelines.md).

### Read the `CONTROLLERS:` line first

It is one line in the output, and the judging rules below **invert** on it:

| Line | What the image is | How to read it |
|---|---|---|
| `CONTROLLERS: executed` | controllers ran: real bound values, real model rows, real composer output | *What you cannot judge* shrinks — a blank bound field **is** a defect |
| `CONTROLLERS: skipped (isolated)` | the default: no Composer, no ViewModel | dimmed expression text and placeholder rows are correct behaviour |
| `CONTROLLERS: failed → isolated` | you asked for controllers; they failed and the isolated render was served instead | read it under the isolated rules, and see the new *What to fix* bullet below |

### Read the `LAYOUT:` block first

A browser *measured* these, so they are facts, not opinions — read them before you open the PNG.
Each line is `rule | locator | measurement`:

```
LAYOUT: 3 findings
  - zero-size         | a[label="Settings"] | 0x0 with text but no box
  - clipped-text      | a[label="Documents"] | text needs 77px, box is 48px
  - viewport-overflow | grid.gp-wide | page scrollWidth 2005 > viewport 1280; widest offender 2000px
```

The locator is the ZUL id when the component has one (`label#breadcrumbCurrent`), otherwise the
component plus a distinguishing attribute (`a[label="Settings"]`) or its style class
(`grid.gp-wide`). It never names a generated id, so it is always something you can find in your own
markup.

| Rule | What it means | What fixes it |
|---|---|---|
| `clipped-text` | the text does not fit the box that clips it, so part of it is cut off | widen the box (`width`/`hflex`), let it wrap, or shorten the text |
| `zero-size` | the component occupies no space at all, and its content is invisible | a missing `height`/`vflex` on it or an ancestor, or a `width: 0` style rule |
| `escapes-parent` | visible content sticks out of an ancestor that clips, so the overhang is cut | give the parent room, or stop the child overflowing it |
| `viewport-overflow` | the page is wider than the viewport, so it needs a horizontal scrollbar; the line names the widest offender | remove the fixed width on the named element, or make it `hflex`/percentage |
| `rows-out-of-view` | a grid, listbox or tree with a fixed `height` cuts one or two rows off the end of a short list, and no scrollbar is drawn (Marble's are hover-only), so the list looks complete and the missing rows are simply not on the page | give the component room for its rows (`rows`, `vflex`, or a taller `height`), or make the list long enough that it plainly scrolls |
| `icon-not-rendered` | a font icon will draw as an empty box: its glyph is there, but the font stack the browser resolved for it cannot supply that glyph | put the icon class on a carrier that keeps the icon font — `iconSclass`, or a plain container — rather than on one whose own `font-family` outranks it |
| `literal-rows-discarded` | rows spelled out in the markup are not on the page, because setting a model discards them. Usually an extraction that moved the data but left the old rows behind | delete the literal `<listitem>`/`<row>`/`<treeitem>` elements. The model is the page's only source of rows now |

Before you act on the block: it is **omitted entirely when there is nothing to report**, it **never
changes the exit code** in this loop (only CI's `--fail-on-layout` does), and it covers **the whole
document**, including what is below the captured fold. `literal-rows-discarded` is the one finding
the PNG cannot confirm: the page renders correctly while the markup keeps rows that display nothing.
Under `CONTROLLERS: skipped (isolated)`, check a `clipped-text` finding on placeholder text against a
`--run-controllers` render before widening a column for it. Details per rule: *Layout findings* in
[references/preview-guidelines.md](references/preview-guidelines.md).

### `STATE:` — what shipped collapsed

Lists each `groupbox`, `nav`, `detail` and `treeitem` (with children) as `open` or `closed`. Nothing
here is a defect by itself — the intended state lives in the mockup or the request — so **read it
against the design, one line at a time**. A mismatch is a real defect, fixed with the `open`
attribute and nothing else; if neither the design nor the request says which state a component
should be in, leave it alone and say so. Omitted when the page has nothing collapsible. Details:
*Collapsible state* in [references/preview-guidelines.md](references/preview-guidelines.md).

### `WARNINGS:` — console and client errors

Besides missing assets, the block carries `console error:` / `console warning:` from the page's own
JavaScript, and **`ZK client error:`** — ZK's client engine failing to bring the page up (an unknown
widget, a failed mount, a missing mold) while the server reports `STATUS: ok` and exit 0. That entry
is the one to take seriously. It often also shows in the PNG as a pale red `N Errors` panel at the
top: the same finding, not markup of yours to fix. The block covers first paint only, so an empty one
is not proof of a clean session; `--debug` prints every console level to stderr. Details: *Console
and client-error warnings* in [references/preview-guidelines.md](references/preview-guidelines.md).

### If you are scripting this, not reading it

`--report json[:<path>]` writes the run as one JSON object for a CI or corpus job — see *The JSON
report* in [references/preview-guidelines.md](references/preview-guidelines.md). Doing Step 5 by
hand, do not pass it: you already have the same information on stdout.

### What to fix

Judge **structure**, not pixels and not data. Fix only these:

- **An error page instead of the page** (the script exits 1 and prints `PHASE`, `MESSAGE` and `LOCATION`). A real ZUL bug — fix it at the reported location.
- **"Unknown component `<x>`"** — the jar defining that component is not on the classpath. Either the tag is a typo, or an add-on dependency is missing; ask the user rather than deleting the component.
- **Missing or extra sections** compared with what Step 1 asked for.
- **Wrong region placement** — a sidebar rendered under the content, a missing header, tab content sitting outside its `<tabpanel>`.
- **Wrong component choice** — a data table rendered as a plain stack of labels, a form field that isn't the input type requested.
- **Broken layout** — content clipped or overflowing, a horizontal scrollbar on a page meant to fit, a region collapsed to zero height, widgets overlapping, an `hflex`/`vflex` that visibly did not take. The `LAYOUT:` block names all of these precisely, with the component and the measurement — fix those first, before anything you are judging by eye.
- **Raw unstyled HTML** where a ZK component was intended.
- **An asset the page asked for and did not get** — a `WARNINGS` line naming a missing image,
  stylesheet or script is a real miss: check the path first and the `DOCROOT:` line second. A `~./`
  URL means a jar is missing from the classpath; ask the user about the dependency.
- **`icon-not-rendered` in `LAYOUT:`** — the icon class is on a carrier that overrides the icon font;
  *Icons* in [references/ui-to-component-mapping.md](references/ui-to-component-mapping.md) says
  where to move it. Trust the finding over a theory about webfonts.
- **A `ZK client error:` naming an unknown widget or a failed mount** — an add-on's client-side JS
  package is missing. Check the 404 entries and the classpath and ask the user; never rewrite working
  markup for it.
- **`literal-rows-discarded` in `LAYOUT:`** — delete the literal rows it names, after checking that
  the controller really does supply them.
- **A `STATE:` line that disagrees with the design** — fix it with the `open` attribute only.
- **`CONTROLLERS: failed → isolated`** — the `WARNINGS` entry names the failing class and first
  cause. That is a defect in the **controller** (or a missing build), not in the ZUL: fix it there or
  report it, never hard-code values into the markup. The screenshot is still valid as an isolated
  render.
- **A `DISABLED:` or `EMPTY:` line the page does not explain**, and anything in *What no measurement
  covers* — see those sections. These are the states a first paint shows the user before they have
  done anything, so they are part of the page, not polish.

### When the image shows a defect but not its cause

An empty box where an icon belongs, a component you cannot find, a colour or width nobody asked for:
the PNG proves something is wrong, says nothing about why, and re-rendering produces the same PNG.
**Probe the element instead of re-rendering.** `--probe '<css-selector>'` reports every match as the
browser built it — opening tag, measured box, computed styles. ZK's DOM ids are generated, so a
component with a ZUL id is probed as `$id` (`label#total` in `LAYOUT:` becomes `--probe '$total'`,
and `'$total .z-label'` reaches inside it); the other selectors are plain CSS against the DOM. `--dump-dom` writes the whole post-mount DOM to a file to grep when you do not yet know
what to ask for. The served response is only a bootstrap that restates your `.zul`; the DOM is where
the page exists. Details: *Probing the rendered DOM* in
[references/preview-guidelines.md](references/preview-guidelines.md).

```bash
uv run --with playwright preview-zul.py page.zul --probe '[class*="z-icon-"]'
```

### What you cannot judge from this image

The preview renders the **first paint only**. With `CONTROLLERS: skipped (isolated)` or
`failed → isolated` it also runs **no ViewModel and no Composer**, and everything below is the
renderer behaving correctly. Do **not** "fix" it, do not report it as a flaw, and do not let it
drive a re-render:

- **Bound values shown as dimmed expression text** (e.g. a literal `vm.customer` inside a textbox) — the ViewModel never runs. This is the renderer being correct, and it is also why a new model-driven page is written with literal data first (Step 2): you cannot measure a layout against text that is not the text it will hold.
- **Placeholder rows** in a `<grid>`/`<listbox>`/`<tree>` whose `model` is bound (e.g. rows reading `each.product`) — dimmed sample rows keep the component's real geometry.
- **A whole section missing where an `<include>` has a bound `src`** — this one is *not* placeholdered. A constant literal (`src="@load('~./page.zul')"`) is included for real; anything the ViewModel supplies (`src="@load(vm.page)"`) leaves `src` unset, so the include contributes **nothing** and you see a silent gap, not dimmed text. Adding a hard-coded `src` to "fix" the gap breaks the real page.
- **Anything a Composer or ViewModel would populate** — default values, initial selections, computed labels, i18n text. `apply="..."` composers are no-ops here.
- **Anything requiring a server round-trip** — an event handler in a Composer, ViewModel or zscript (`onClick='...'` does not run), paging, sorting, data loaded on demand, a `<window>` opened by an event. Client-side `w:` handlers *do* run, and so does top-level `<zscript>`. What opens client-side is reachable: a tab switch, a dropdown or popup, a groupbox or a literal tree item expanding — `--click` performs those before the capture (see `HIDDEN:` below).
- **Theme-dependent colours and spacing** when the theme jar isn't a project dependency.
- **Exact spacing, font rendering, sub-pixel alignment, or a colour that is merely close** to the mockup.
- **Data content from the mockup** — sample data will differ. Compare the *shape* of the UI, not the values in it.
- **In a `--full-page` capture: the image height, and where a `position: fixed` element sits.** Both
  refer to the `SIZE:` viewport, not to the stitched image — see *Choosing the viewport* in
  [references/preview-guidelines.md](references/preview-guidelines.md).

**Under `CONTROLLERS: executed`, the first four bullets above no longer apply** — dimmed expression
text, placeholder rows, the missing bound-`src` section and "anything a Composer or ViewModel would
populate" are all real output now. There, a bound field rendered blank, a data table with no rows,
or a section still missing **is a defect** — in the controller if it never supplied the value, in
the ZUL if the binding names the wrong property. Everything from *"Anything requiring a server
round-trip"* down still holds in both modes.

### `HIDDEN:` — what the image does not show

Lists each component hidden at first paint (outermost only), with its `visible` expression from the
`.zul` when it has an id. A detail pane gated on a selection or a "no results" message has a second
layout this image never reached, and defects hide there preferentially. For each entry the request
expects to be seen, render the state that shows it. When it opens client-side — an unselected tab,
a popup or dropdown, a collapsed groupbox or tree item — pass `--click` with what a user would
click: `--click '$t2'` for `<tab id="t2">`, `--click '$cb .z-combobox-button'` for a combobox's
arrow. ZK's DOM ids are generated, so a ZUL id is written `$id`, never `#id`. The `CLICKS:` line for
each says `ok`, `no match`, `failed`, or `server event` — a click whose handler the preview never
runs, so what it would change is not in the image. A state only the server produces needs a
second render instead (start with a row selected in `@Init`,
render, put it back) and compare the pane's *geometry* across the two. Omitted when nothing is
hidden. See *A page with an empty state* in
[references/preview-guidelines.md](references/preview-guidelines.md) for the measured case.

### `DISABLED:` and `EMPTY:` — what the first paint cannot do yet

`DISABLED:` lists every button, toolbarbutton and menuitem that is disabled at first paint; `EMPTY:`
lists every grid, listbox and tree with no rows, with its `emptyMessage`. Neither is a defect by
itself — a page that waits for a selection starts with both — so read each line as the question the
user will have, and fix the page when the answer is no:

- **A disabled action:** can the user see, near it, what will enable it? A primary action greyed out
  with no reason in sight is a defect. Say it beside the button, or in the empty message of the list
  that feeds it.
- **An empty list:** does its message say what to do next ("Select a customer to see payments"),
  rather than claim nothing exists ("No payments")? A list with no `emptyMessage` shows a blank box.

Both blocks are omitted when nothing is disabled or empty.

### Render the states the request implies

The first paint is one state. After it, render these two as well, using the one-line `@Init`
preselect described under `HIDDEN:` and putting it back afterwards. They are diagnosis renders,
not fix rounds:

1. **The largest record.** Preselect the item whose lists are longest, not `items.get(0)`: the first
   sample record is usually the smallest, and a fixed-height list only cuts rows off when there are
   enough of them. `rows-out-of-view` in `LAYOUT:` then reports it.
2. **One rejected input.** Preset a value the page must refuse (over a limit, a required field left
   empty), so its error message is on the page; `clipped-text` then measures whether it fits.

### What no measurement covers

Before you stop, read the renders once more for these. None of them can be measured, so no block
will name them:

- A value that means "nothing yet" (no payment chosen, nothing applied) must not look like success:
  no green `0.00` before anything happened; show a dash or a neutral colour.
- A list used to pick one item shows that its rows can be picked and which one is picked
  (`checkmark="true"`, or a selected style that stands out).
- Changing an upper choice (customer, payment) that would throw away what the user typed asks first,
  or keeps the input.
- Informational text is not in the error colour.
- One outcome gets one message, not a notification plus an inline line repeating it.

### How many rounds

A round is: render, read, list defects from *What to fix*, fix them, re-run Step 3 validation.
Three rules decide whether there is another one, and each stops something the others cannot see.

- **Fix one defect at most twice.** If the second edit aimed at a defect leaves it there, stop
  editing it. Two edits that changed nothing mean the cause you have in mind is not the cause, so a
  third edit changes markup rather than the defect — and the markup it changes is the part that was
  working. Diagnose it instead (that costs no round, see below) or report it; coming back with a
  measurement is not a third guess. This is the rule that stops blind looping: one defect, edited
  over and over on successive theories.
- **Keep going while the list is shrinking.** A round earns the next one by closing at least one
  defect and introducing none. When a round closes nothing new, stop — the same shape as the
  diagnosis rule below. For the measured half you do not have to hold the count in your head:
  every render prints `LAYOUT: N findings`.
- **At most four fix rounds, per pass.** A backstop for the case the two rules above cannot see —
  defects that trade places, each round closing one and creating another. No page in six measured
  runs needed more than three, so reaching four is itself a finding: say so rather than stopping
  quietly. Pass 1 (the literal layout) and Pass 2 (after extraction) each get their own four,
  because a defect that surfaces after extraction has a different cause — the extraction — from one
  in the layout.
- **The budget counts edits, not renders.** Rendering again to work out *why* something is wrong —
  which element, which measurement, which of two possible causes — is not a fix round and is not
  capped, and neither is a `--probe` or `--dump-dom` run. Nothing has been changed yet, so there is
  nothing to have got wrong twice; what these rules exist to stop is editing on a guess and then
  editing again on the next guess. Stopping with the cause still unknown is how a real defect gets
  shipped, or gets blamed on the preview. Diagnosis has a different stopping rule and it
  is not a number: **stop when the next render would not tell you anything the last one did not.**
  One evaluation run spent six renders isolating a chart animation that was clipping every
  screenshot, and that was the right call — a cap that made it feel like a transgression was
  measuring the wrong thing.
- **Fix only whole defects from that list.** If your list is empty, or everything left on it is in *What you cannot judge*, the page is good enough — say so in one line and stop. "Good enough" means every requirement from Step 1 is visibly present, in the right region, in the right kind of component, and nothing is clipped or overlapping.
- **A model-driven page spends Pass 1's rounds on the literal version.** Settle the layout while the
  data is still in the markup, then extract and re-render once with `--run-controllers`. That render
  is not a fix round — it checks the extraction, not the layout — and if the page looks different
  afterwards, the extraction is what changed it. Anything it does find belongs to Pass 2 and is
  fixed on Pass 2's budget.
- **Never edit the ZUL for a cosmetic difference alone.** Chasing pixels against a mockup costs rounds and regresses working markup.
- **If a round left the page worse than it found it, revert that edit and stop.** A fix that
  regressed something is evidence the defect is not understood yet, and the page you already had is
  worth more than the next guess at it.
- When you stop with a defect still open, **tell the user** what it is and what you tried. Do not
  keep rendering.
- **Say how many fix rounds you spent, and what is still open.** A budget nobody is told about
  cannot be checked afterwards — the same reason Step 1 names the defaults it used. Report the final
  image path too, so the user can look at the page themselves.

For classpath resolution details, the docroot rules, and what each `PREVIEW_SKIPPED` reason means, see [references/preview-guidelines.md](references/preview-guidelines.md).