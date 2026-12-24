---
name: zul-writer
description: >
  Generates ZK Framework ZUL pages (.zul) through a structured 6-step workflow: requirements clarification with an acceptance spec, ZUL generation, validation, controller generation, a rendered-image self-review, and an independent verification of the spec.
  Every step also stands alone, so use this skill for a single step too — validating an existing .zul, writing the Composer/ViewModel for a page that already exists, or just rendering a .zul to a preview PNG without touching it.
  Supports both MVC (Composer-based) and MVVM (ViewModel-based) patterns, ZK 9/10/11 (including ZK 11's Marble utility classes), and visual analysis for screenshot-to-ZUL conversion.
  Use when the user asks to create a ZUL page, build ZK UI components (forms, grids, dashboards, borderlayouts), convert an image/mockup to ZUL code, edit or extend an existing ZUL page, move a page's hard-coded data into a Composer/ViewModel, validate/fix a .zul that errors, preview/screenshot/see what a ZUL page looks like, or work out why a rendered page looks wrong — a blank icon, a clipped label, an element that is not there, a colour or width nobody asked for.
license: MIT
compatibility: >
  Designed for Claude Code, Gemini CLI, and GitHub Copilot/Cursor.
  Requires access to local skills/zul-writer/assets/ and skills/zul-writer/references/ directories.
metadata:
  author: hawk
  version: "3.28.0"
---
# ZUL Writer

## Workflow Overview

1. **Clarify Requirements** — page purpose, pattern, layout, asking only what `scripts/clarify.py` leaves open; ends with the acceptance spec — [steps/1-clarify.md](steps/1-clarify.md)
2. **Generate ZUL** — [steps/2-generate-zul.md](steps/2-generate-zul.md)
3. **Validate ZUL** — [steps/3-validate.md](steps/3-validate.md)
4. **Generate Controller Class** — ViewModel or Composer — [steps/4-controller.md](steps/4-controller.md)
5. **Preview & Self-Review** — render the page to an image and check it against the requirements — [steps/5-preview-review.md](steps/5-preview-review.md)
6. **Independent Verification** — another agent runs the acceptance spec against the live page — [steps/6-verify.md](steps/6-verify.md)

**A page built or changed in behaviour is done only when Step 6's result file exists and your final
report quotes its counts.** Steps 1 and 6 bracket the work: the spec is fixed before any markup, and
the page is judged by an agent that did not write it.

**Alternative entry**: given a UI image (screenshot/mockup), first do the visual analysis in
*From a mockup* in [references/ui-to-component-mapping.md](references/ui-to-component-mapping.md).

All scripts live in this skill's base directory (the "Base directory for this skill:" header) and run
as `uv run <skill-base-dir>/scripts/<script>.py`.

### Run only the steps the request needs

The six steps are entry points, not a chain. Someone who hands you a finished `.zul` and asks what
it looks like wants Step 5 and nothing else — interviewing them about MVC vs MVVM, or "improving"
their markup on the way past, costs them a page they were happy with.

| What the user asks | Steps to run |
|---|---|
| "Build me a page that…", "turn this mockup into ZUL" | 1 → 6, the whole workflow |
| "Preview / screenshot / show me what `foo.zul` looks like" | 5 |
| "Why is this icon a blank box / this label clipped / this section missing?" | 5, then `--probe` the element |
| "Is this ZUL valid?", "why won't this page parse?" | 3 |
| "Does ZK 10 have a `<togglebutton>`?", "can `<charts>` take `sclass`?" | neither — answer from the schema with `--describe` (guideline 3 of [Step 2](steps/2-generate-zul.md)) |
| "Write the ViewModel for this page" | 4 |
| "Move this page's data into a ViewModel/Composer" | the extraction pass in Step 2 → 4 → 5 with `--run-controllers` |
| "Add a column to this grid", "make the sidebar narrower" | 2 on the existing file → 3 → 5 if the change is visible |
| "Make the total update when…", "add a Delete action" — a change to what the page does | 1 (the spec only) → 2 → 3 → 4 → 5 → 6 |
| "Build a page for this ViewModel/Composer we already have" | 1 → 6, nothing to extract — see *Model-driven pages* in [Step 2](steps/2-generate-zul.md) |

**A model-driven page runs Step 5 twice, and the second time is not a fix round**: 1 → 5 settles the
layout on literal data, then 2 → 4 → 5 once more moves the data into the controller and checks it;
Step 6 runs on that final page, never on the literal-data one.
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

**Edit files with your editor tool, not `sed -i`** — in every step that edits a file. BSD `sed -i` on
macOS reads the next argument as a backup suffix, so `sed -i 's/…/'` fails and the file stays
unchanged. After any scripted edit, confirm the change landed (`grep -n`, plus `grep -n "\\\\'"` for
a stray `\'`) before you render.

---

## Each step lives in its own file

**Read a step's file before you run that step, every time** — the list above names each step, the
file holds its rules. Acting on the step's name alone skips the rules that broke real pages. When a
request needs only one step, read only that step's file.

