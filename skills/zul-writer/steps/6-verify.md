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
  control does not exist. Say which; a missing control the request asked for is a **fail**.

**A layout defect in a check's render is a fail**, even when every `Expect` holds: any `LAYOUT:`
finding other than `below-fold`, `flat-buttons` and `empty-fill`, and any text you can see is cut
off. Quote the finding. States after a step are where these hide, and Step 5 renders only the
first paint when this step follows.

The verifier does not read the code and does not edit anything. When a label differs from the spec
("Qty" for "Quantity") it uses the evident control and notes it; that is not a fail. `CLICKS:` lines
that read `server event` (not `ok (server)`) mean the launcher could not run the handler: those
checks are *cannot check*, never pass.

**Result file:** `<page-name>.acceptance-result.md` beside the spec: one line per check, `C2 | fail |
seen …`, then the counts (pass / fail / cannot check) and the round number.

## Fix, then a second round

Read each fail, find the cause in your code, fix it, re-run Step 3 ([3-validate.md](3-validate.md))
and a Step 5 render. Its fails are defects of the page, not of the spec: if you believe one is wrong,
re-read the request; when the request supports the page, say so in the report — never edit the spec
to make it pass. **A fail because your page is stricter than the request** (it refuses a blank line
the spec let through) is not fixed by dropping the rule: keep the rule when a user would expect it,
and name it in the report as a choice the request did not make.

Then start **another new** verifier for round 2, in the foreground again. It is not optional, and
your own render of the fixed state does not replace it. **A fail is fixed only when a verifier saw it
pass.** Round 2 runs, from the same spec:

- every check that failed in round 1;
- every check whose *Steps* or *Expect* names a control or a value that one of those failed checks
  names — a fix to the Quantity handler can break another check that types into Quantity.

Give it the round 1 result file so it can pick those checks; it appends a round 2 section to the
result file. Two rounds at most: whatever still fails goes into the final report as an open defect,
with what you tried. When round 1 has no fail, there is no round 2. **Make every change before the
last round**; an edit after it is one no verifier saw, so list each such edit in the report as
*unverified*.

## Without subagents

Run *What the verifier does* yourself as a separate pass after Step 5: read only the spec, run every
check as written, record results the same way. Say in the final report that the verification was not
independent.

## Report

Quote the result counts of the last round (pass / fail / cannot check), list every assumption from
the spec, and every fail still open.
