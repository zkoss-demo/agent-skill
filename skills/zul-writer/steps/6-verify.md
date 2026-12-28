# Step 6: Independent Verification

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs. The spec this step runs was written at the end of Step 1 ([1-clarify.md](1-clarify.md)), as [references/acceptance-spec.md](../references/acceptance-spec.md) describes.

Run it when Step 1 wrote `<page-name>.acceptance.md` — every request that builds a page or changes
what a page does. **The work is not done until this step's result file exists and your final report
quotes its counts.** A last render that looks right is not this step: Step 5 is you judging your own
page; here an agent that did not write the code judges it, which is the only reason the step exists.

Compile first (`mvn -o compile` / `gradle classes`): the verifier runs your controllers.

## Start the verifier, and wait for it

Start a **new** subagent (Claude Code: the Agent/Task tool; others: whatever starts a fresh agent with
its own context) — not the one that wrote the spec, and never you. **Run it in the foreground and
wait for its result**: a verifier left running in the background reports after you have delivered,
so its fails reach nobody. Give it only:

- the spec path, the page path, the project root;
- this file's path, with the instruction "run the checks as *What the verifier does* describes and
  write the result file";
- the preview command: `uv run <skill-base-dir>/scripts/preview-zul.py <page> --run-controllers`,
  and *Clicking and typing before the capture* in
  [references/preview-guidelines.md](../references/preview-guidelines.md).

Never give it your code, your plan or your opinion of the page.

## What the verifier does

**One preview per check**: the check's steps as `--type`, `--select`, `--click`, `--drag` in order,
by label (`--type 'text=Quantity=5'`), plus `--dump-dom` to read the values. Then read the image and
the DOM and decide:

- **pass** — every `Expect` holds; quote the values seen.
- **fail** — quote what was seen against what was expected (`Grand Total 39.68, Total Lines 0.65 +
  Tax 0.03 = 0.68`). A fail without the values seen is not a result.
- **cannot check** — the preview cannot reach the state (a file upload, server push) or a step's
  control does not exist. Say which; a missing control the request asked for is a **fail**. A state
  the sample data cannot reach is not this: see *Data the sample cannot reach* below.

**Layout defects are recorded once each, apart from the checks.** In every render, record
every `LAYOUT:` finding not tagged `[prompt]`, and any text you can see is cut off. States after a step are where these hide, and Step 5 renders only the first paint when
this step follows. A defect is one element with one finding (`grid.z-grid-body` rows-out-of-view):
list it once, as `L1`, `L2` …, with the finding quoted and the checks whose renders showed it. It
does not change those checks' verdicts — a check passes or fails on its own `Expect` — so one short
grid does not turn forty checks into forty fails. Each open `L` counts as a fail in the totals.

The verifier does not read the code and does not edit anything. When a label differs from the spec
("Qty" for "Quantity") it uses the evident control and notes it; that is not a fail. `CLICKS:` lines
that read `server event` (not `ok (server)`) mean the launcher could not run the handler: those
checks are *cannot check*, never pass.

**Data the sample cannot reach.** When a check needs data the page's sample does not hold (an empty
list, a name too long to fit, more rows than one screen), the verifier may copy the ViewModel or
Composer, change **only the sample data** in the copy, and render with `--replace
<project source>=<copy>` (*Rendering with an edited copy* in preview-guidelines). That is the one
file it reads and the one thing it changes: never the page, never a method's logic, never the
project's own files. Its result line ends with `(data copy: <what was changed>)`, so the writer can
tell which states the shipped sample never shows.

**Result file:** `<page-name>.acceptance-result.md` beside the spec, under a `## Round 1` heading: one
line per check, `C2 | fail | seen …`; a *Layout defects* section, one line per defect, `L1 |
grid.z-grid-body rows-out-of-view "0 of 1 rows in view" | seen in C5, C8, C9`. Round 2 is a
`## Round 2` section with the re-run checks only. Then check the file, which counts and numbers the
rounds itself:

```bash
uv run <skill-base-dir>/scripts/check-acceptance.py <page>.acceptance.md <page>.acceptance-result.md
```

Exit code 1 lists what is malformed (a check without a line, a fail without `seen <value>`); the
verifier fixes the file before reporting. Its `CHECKS:` and `LAYOUT_DEFECTS:` lines are the counts
the final report quotes.

## Fix, then a second round

Read each fail, find the cause in your code, fix it, re-run Step 3 ([3-validate.md](3-validate.md))
and a Step 5 render. Its fails are defects of the page, not of the spec: if you believe one is wrong,
re-read the request; when the request supports the page, say so in the report — never edit the spec
to make it pass. **A fail because your page is stricter than the request** (it refuses a blank line
the spec let through) is not fixed by dropping the rule: keep the rule when a user would expect it,
and name it in the report as a choice the request did not make.

Then start **another new** verifier for round 2, in the foreground again. It is not optional, and
your own render of the fixed state does not replace it. **A fail is fixed only when a verifier saw it
pass.** Round 2 runs, from the same spec, the checks the script lists after round 1: `ROUND2_FAILED:` (every
check that failed) and `ROUND2_LAYOUT:` (one check per layout defect, the render that showed it). Add
the one thing it cannot see: every check whose *Steps* or *Expect* names a control or a value that a
failed check names — a fix to the Quantity handler can break another check that types into Quantity.
A new defect any round 2 render shows is added as a new `L`.

Give the verifier the round 1 result file and that list; it appends a `## Round 2` section to the
result file and runs the script again. Two rounds at most: whatever still fails goes into the final report as an open defect,
with what you tried. When round 1 has no fail, there is no round 2. **Make every change before the
last round**; an edit after it is one no verifier saw, so list each such edit in the report as
*unverified*.

## Without subagents

Run *What the verifier does* yourself as a separate pass after Step 5: read only the spec, run every
check as written, record results the same way. Say in the final report that the verification was not
independent.

## Report

Quote the script's `CHECKS:` and `LAYOUT_DEFECTS:` lines for the last round, list
every assumption from the spec, and every fail and layout defect still open.
