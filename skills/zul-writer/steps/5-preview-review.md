# Step 5: Preview & Self-Review

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs. When `BINDINGS:` reports a problem, the forms that parse are guideline 6, *MVVM binding expressions*, in [2-generate-zul.md](2-generate-zul.md).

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
[references/preview-guidelines.md](../references/preview-guidelines.md).

**Viewport** — default 1280x900; set it with `--width W --height H` (there is no `--size`), and
`SIZE:` reports the one used. Against a mockup, a page meant to scroll or a `vflex`
shell, see *Choosing the viewport* in [references/preview-guidelines.md](../references/preview-guidelines.md).

**Requires Java 17+ and Chrome or Edge.** The first run downloads and verifies the render helper
(~500 KB) into `~/.cache/zul-writer/`. Then **read the PNG** with your image tool; if the user gave a
mockup, re-read it and compare the two side by side.

**Read the whole report; never pipe it through `tail`, `grep` or `head`.** An empty `grep` is also what
a failed render prints, so it cannot mean "no findings", and `tail` drops `STATUS:` and `CONTROLLERS:`.
The `SUMMARY:` line under `STATUS:` counts every finding block; any count above zero means read that
block, and the full report is also saved as `<png name>.report.txt` beside the PNG.

## When there is no preview

Exit **2** with a `PREVIEW_SKIPPED:` line **is not a defect in the ZUL**. Report it in one line and
finish normally; never describe a screenshot you did not see. For the one allowed retry and each
reason's remedy, read *`PREVIEW_SKIPPED:` reasons* in
[references/preview-guidelines.md](../references/preview-guidelines.md).

## Read the `CONTROLLERS:` line first — the judging rules invert on it

| Line | What the image is | How to read it |
|---|---|---|
| `CONTROLLERS: executed` | controllers ran: real values, rows and composer output | a blank bound field **is** a defect |
| `CONTROLLERS: skipped (isolated)` | the default: no Composer, no ViewModel | dimmed expression text and placeholder rows are correct |
| `CONTROLLERS: failed → isolated` | controllers failed; the isolated render was served | read it as isolated; the failure is a *What to fix* item |

## The other output blocks

Each is omitted when it has nothing to report. Read them **before** the PNG: a browser measured
them, so they are facts. Locators use the ZUL id (`label#total`) or a distinguishing attribute
(`a[label="Settings"]`) or style class — never a generated id.

| Block | What it says | How to act |
|---|---|---|
| `BINDINGS:` | ZK's own check of every binding annotation on the page, templates included, one `!` line per problem with its line; printed on every rendered page (a count, `nothing to check`, or why it was skipped) | each `!` is a defect the image cannot show — fix it first; see *Binding check* in [references/preview-guidelines.md](../references/preview-guidelines.md) |
| `LAYOUT:` | measured defects, one per line `rule \| locator \| measurement`; covers the whole document, also below the fold; never changes the exit code | fix these first — see the paragraph below the table |
| `STATE:` | each `groupbox`/`nav`/`detail`/`treeitem` with children, `open` or `closed` | compare against the design line by line; a mismatch is fixed with `open` only; if nothing says which state is wanted, leave it and say so |
| `WARNINGS:` | missing assets, `console error/warning:`, **`ZK client error:`** | a client error means the page did not come up even with `STATUS: ok` — often a pale red `N Errors` panel in the PNG. First paint only, so empty is not proof |
| `HIDDEN:` | components hidden at first paint, with their `visible` expression | a state this image never reached — see *Other states* |
| `DISABLED:` / `EMPTY:` | disabled actions; grids/listboxes/trees with no rows and their `emptyMessage` | not a defect by itself — read *Disabled and empty* in [references/preview-guidelines.md](../references/preview-guidelines.md) |
| `NEXT:` | after a `--run-controllers` render with something hidden or empty: the states this image never reached | render them before you judge the page — see *Other states* |

**When `LAYOUT:` has findings**, look each rule up in the table under *Layout findings* in
[references/preview-guidelines.md](../references/preview-guidelines.md) for what it means and its fix.
Trust `icon-not-rendered` over a theory about webfonts.

Under `CONTROLLERS: skipped (isolated)`, check a `clipped-text` on placeholder text against a
`--run-controllers` render before widening a column. Per-rule details, `STATE:` and `WARNINGS:`
internals, and `--report json` for CI jobs are in [references/preview-guidelines.md](../references/preview-guidelines.md).

## What to fix

Judge **structure**, not pixels and not data. Fix only these:

- **An error page** (exit 1 with `PHASE`, `MESSAGE`, `LOCATION`) — a real ZUL bug at that location.
- **"Unknown component `<x>`"** — a typo, or a missing add-on jar; ask rather than delete it.
- **Missing or extra sections**, **wrong region placement** (sidebar under the content, tab content
  outside its `<tabpanel>`), **wrong component choice** (a table rendered as a stack of labels).
- **Broken layout** — clipping, overflow, a collapsed region, overlap, a flex that did not take.
  Fix the `LAYOUT:` findings first, before anything judged by eye. A defect rule is not yours to
  waive with a reason; fix it, or list it as an open defect in your final report. Only `below-fold`
  (not a main action "cut by the fold"), `flat-buttons` and `empty-fill` (only for a meant empty
  area, such as a drop zone) are prompts you may keep with a stated reason.
- **Raw unstyled HTML** where a ZK component was intended.
- **A missing asset in `WARNINGS`** — check the path, then the `DOCROOT:` line; a `~./` URL means a
  jar is missing, so ask about the dependency.
- **A `ZK client error:` naming an unknown widget or failed mount** — an add-on's client JS is
  missing; check the 404s and classpath and ask. Never rewrite working markup for it.
- **A `STATE:` line that disagrees with the design**, fixed with `open` only.
- **`CONTROLLERS: failed → isolated`** — `WARNINGS` names the failing class and cause. The defect is
  in the **controller** or the build: fix it there or report it, never hard-code values into the ZUL.
- **An unexplained `DISABLED:`/`EMPTY:` line**, and anything in *What no measurement covers*.

## When the image shows a defect but not its cause

Re-rendering gives the same PNG. **Probe instead**: `--probe '<css-selector>'` (a ZUL id is written
`$id`, never `#id`) or `--dump-dom` — see *Probing the rendered DOM* in
[references/preview-guidelines.md](../references/preview-guidelines.md).

## What you cannot judge from this image

First paint only. Under `skipped (isolated)` or `failed → isolated`, these are the renderer behaving
correctly — do not "fix" them, report them, or re-render for them: **bound values as dimmed
expression text** and **placeholder rows** (the controller never ran — why a model-driven page starts
with literal data); **a missing section where `<include>` has a bound `src`** (`src="@load(vm.page)"`
contributes nothing; a constant `src="@load('~./page.zul')"` is included, and hard-coding `src`
breaks the real page); **anything a Composer or ViewModel would populate**.

Under `CONTROLLERS: executed` those become real output, so a blank field, an empty table or a missing
section **is a defect** — in the controller if it never supplied the value, in the ZUL if the binding
names the wrong property. When the launcher keeps that page live (launcher 2.1.0+; `CLICKS:` rows
read `ok (server)`), steps run the real handlers. Otherwise **anything needing a server round-trip**
— server event handlers (`server event … not shown`), paging, sorting, on-demand data, a window
opened by an event — cannot be judged; client-side `w:` handlers, top-level `<zscript>` and
client-side openings (`--click`) do run.

In every mode you cannot judge theme colours and spacing when the theme jar is not a dependency;
exact spacing, fonts, sub-pixel alignment, near-miss colours; mockup data values (compare shape, not
values); and, in a `--full-page` capture, the image height and where a `position: fixed` element
sits (both refer to the `SIZE:` viewport).

## Other states

**When Step 6 follows** (Step 1 wrote an acceptance spec), skip this section: Step 6 renders every
state the spec names, through an agent that did not write the page, and records every layout defect in
any of them. Here, judge the first paint, then go on. Otherwise:

**List the states the requirements describe** — after a selection, after a step change, after a
rejected input, the largest record, a list at its longest, an empty result — plus every `NEXT:` line
and every `HIDDEN:` region the request expects to be seen. **Render each one before you stop**; defects
hide in the states the first paint never reached. On a live render, reach each the way a user would,
steps in order: `--click '$id'`, `--type '$id=text'`, `--select '$assignee=Alice Wong'` (or by label:
`--select 'text=Status=Resolved'`), `--drag 'text=SD-1001=>text=In Progress'`. A `no match` row ends
with `try: …` locators; `ok (server)` means the handler ran, while a type row reading `value changed`
or `rejected` is a state to fix or report. Locators, step order and preselecting a state in a
`--replace` copy of the controller: *Clicking and typing before the capture* and *Rendering the other states* in
[references/preview-guidelines.md](../references/preview-guidelines.md). These are diagnosis renders, not
fix rounds. **Unchecked** is only for a state the preview cannot reach (a file upload, server push,
an isolated render) — "I did not click it" is not a reason. Then read the renders against *What no
measurement covers* item by item.

## What no measurement covers

Read the renders once more against this list before you stop. Each item is the default behaviour,
not an open design question: when the request is silent, build what it says instead of asking. The
reasons, the ZK way to do each and what judges flagged are in
[references/usability-checklist.md](../references/usability-checklist.md) — read it once per page.
The preview measures some of these (`cut-rows`, `cell-ellipsis`, `empty-fill`, `small-target`,
`popup-covers`, `click-blocked`, `feedback-far`, `flat-buttons`, a main action under `below-fold`);
the rest is yours to read.

- **Nothing yet looks like nothing**: no green `0.00` before anything happened; an empty list before
  the first search says what to do, not "No results".
- **Charts** name their unit and granularity; each point covers the period its label names.
- **A pick-one list** shows that rows can be picked and which one is (`checkmark="true"`).
- **Changing an upper choice** that would discard input asks first, or keeps the input.
- **Colour carries one meaning**: informational text is not in the error colour; a legend's colour
  is not reused; categories get a legend.
- **One outcome, one message.**
- **Button hierarchy**: one primary action per view; the rest `z-button-outlined` / `z-button-text`
  (not `z-button-secondary`); a destructive choice in a confirmation needs your own modal `<window>`.
- **Sample data agrees with itself**: totals, KPIs and charts equal what they summarise, in every view;
  counts beside a filter follow it.
- **Every input has a visible label**; a placeholder is not one.
- **Read-only values** use `readonly`, not `disabled`; a final record locks every field the same way.
- **A child row's text starts right of its parent's text.**
- **Column widths follow content**; numbers right-aligned; a growing figure has room for one more digit.
- **Scroll areas** never cut a row with no cue, never show only one or two rows, never leave a large
  empty area under short content.
- **First screen** (1366×768) shows the primary action and the key content.
- **Notifications** open beside their control (`"start_center"`) or inline, never on the data or
  control needed next; success gets feedback in a success style.
- **Messages follow the state** and appear next to the control that caused them.
- **An irreversible action names its target** beside its button.
- **Prevent, then explain**: offer only choices that fit a known limit; a rejection says what would
  work; one word keeps one meaning.
- **Validation errors** sit at the field, name the broken rule, do not cover the values needed to fix
  the input, and mark the field; required fields are marked before the first submit.
- **Figures in a column line up**: `tabular-nums`, amounts right-aligned in cell and input, time zones
  named.
- **Clickable items look clickable at rest** (a chevron, a "+"); small controls are at least 24×24 px
  and their centre is not under another element.
- **The selection stays findable** when a collapse, filter or page change hides it.

## How many rounds

A round is: render, read, list defects from *What to fix*, fix them, re-run Step 3 ([3-validate.md](3-validate.md)). **Every pass ends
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
- **Try a fix on a copy first.** `--replace <file>=<edited copy>` renders the page with the copy in
  the file's place and leaves the project untouched (*Rendering with an edited copy* in
  [references/preview-guidelines.md](../references/preview-guidelines.md)). That is diagnosis; editing
  the real file once the copy proved the fix is the round.
- **Fix only whole defects from the list.** When it is empty, or holds only *What you cannot judge*
  items, the page is good enough: every Step 1 requirement visibly present, in the right region and
  kind of component, nothing clipped or overlapping. Say so in one line and stop.
- **The post-extraction `--run-controllers` render is not a fix round**; anything it finds belongs to
  Pass 2's budget, and its cause is the extraction.
- **Never edit the ZUL for a cosmetic difference alone.**
- **If a round left the page worse, revert that edit and stop.**
- **Report** the fix rounds spent, every defect still open with what you tried, and the final image
  path.

## After the last round

When Step 1 wrote an acceptance spec, this step is not the end: go on to Step 6
([6-verify.md](6-verify.md)) before the final report.

Classpath resolution, docroot rules and every `PREVIEW_SKIPPED` reason:
[references/preview-guidelines.md](../references/preview-guidelines.md).
