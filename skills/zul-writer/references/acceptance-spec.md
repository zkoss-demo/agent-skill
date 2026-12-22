# Acceptance spec and independent verification

Read this at the end of Step 1 when the request builds a page or changes what a page does, and again
at the end of Step 5. Not for a request that only validates, previews or answers a question.

**Why.** The defects that reached users in evaluation runs were not ones a writer missed by
carelessness: a value that stayed stale after the input it depends on changed, a message that stayed
after its cause was fixed, a rejected `0` left in a box while the totals used the old value. The
writer had checked each page, against what it had built. A check written *before* the code, from
the request alone, and run by an agent that did not write the code, does not share those
assumptions. That is the whole method: **the spec is fixed before Step 2, and someone else runs it.**

## 1. Write the spec (end of Step 1, before any markup)

**Who writes it.** Start a subagent if your platform can (Claude Code: the Agent/Task tool; others:
whatever starts a fresh agent with its own context). Give it only:

- the user's request, word for word, and the mockup path if there is one;
- the Step 1 answers (pattern, static or model-driven, layout, defaults you chose);
- this file's path, with the instruction "write the acceptance spec as section 1 to 3 of this file
  describes; do not design the page".

Never give it your plan, component choices or code — the spec must not know how the page will be
built. With no subagent available, write the spec yourself now, before Step 2, and do not edit it
after you have started the markup except to answer a question the user answered.

**Where.** `<page-name>.acceptance.md` in the current working directory, beside where the preview
image goes (`order.zul` → `./order.acceptance.md`). Not under `src/`: it is not part of the app.

**Format.**

```markdown
# Acceptance: order.zul

## Assumptions
- A1: Changing the payment recalculates the applied amount (the request does not say; a stale
  amount would contradict the total).

## Checks
| ID | Start | Steps | Expect |
|---|---|---|---|
| C1 | first paint | — | Status shows "Draft"; Grand Total = Total Lines + Tax |
| C2 | one line, Quantity 2 | type Quantity = 5 | that line's Amount = 5 × its Unit Price; Total Lines, Tax and Grand Total change to match |
| C3 | one line | type Quantity = 0 | the field is marked with a message; Amount and every total still agree with the Quantity the box shows |
```

- **Steps name controls by the words a user reads**, taken from the request ("Quantity", "Complete",
  "Vendor"): type, select, click, drag. Nothing else — every step must be something a user can do.
- **Expect what can be seen**, and say it as a relation when the request gives no data: "Grand Total
  = Total Lines + Tax", "the count beside the filter equals the rows listed", "the message is gone".
  The writer invents the sample data later; a relation holds for any data.
- **One behaviour per check.** A check that fails must say what is wrong without a second reading.

## 2. The checks every spec contains

List what the page will have, from the request, then add **every** check below that applies. These
are the defect kinds evaluation runs found most often; a spec without them misses what a writer's own
review misses.

| When the page has… | Add a check that… |
|---|---|
| a validation rule (required field, range, format, a refused action) | triggers it → the message appears at the field → corrects the input → **the message is gone** and the action now succeeds |
| a computed value (total, count, subtotal, status, summary, chart) | changes **each** input it depends on, one per check (edit, add, remove, select) → the value follows every time |
| an input the page refuses (`0`, negative, too long, out of range) | enters it → afterwards the box, the message and every value computed from it agree; no total uses a number the box no longer shows |
| a filter, search or tab that narrows a list | applies it → every count, total and chart beside the list matches what is listed |
| a selection that drives other content (master-detail, a dropdown, a step, a chosen record) | switches to a **second** choice → everything that depends on the choice shows the second one; nothing kept from the first |
| a final or locked state (completed, approved, submitted, read-only) | reaches it → every field and every edit/add/remove action is locked the same way |
| an irreversible action (delete, remove, discard) | starts it → a confirmation names the target, cancel changes nothing, confirm removes exactly that target |
| a value shown in more than one place (a header and a row, a badge and a list) | changes it in one place → every other place shows the new value |
| an empty state (no rows yet, no results) | reaches it → the page says what to do, no stale figures remain |

Then add the checks the request itself states ("the Save button is disabled until…"), and one
first-paint check of what must be visible without any step.

## 3. Ask only what changes an expected result

When writing a check needs a fact the request does not give — "on a payment change, is the applied
amount kept or recalculated?" — that is a question. **Ask only those**, all at once, at most three;
each with the answer you would assume. A question whose answer changes no `Expect` cell is not
asked. With no one to ask (see *When there is no one to ask* in Step 1), write the assumption under
*Assumptions* with its reason and carry on; the final report lists them.

## 4. Verify (end of Step 5, before you report)

**Who runs it.** A **new** subagent, not the one that wrote the spec and never you. Give it only:

- the spec path, the page path, the project root;
- this file's path with the instruction "run every check as section 4 describes and write the
  result file";
- the preview command: `uv run <skill-base-dir>/scripts/preview-zul.py <page> --run-controllers`,
  and *Clicking and typing before the capture* in `references/preview-guidelines.md`.

Compile first (`mvn -o compile` / `gradle classes`): the verifier runs your controllers.

**How the verifier runs a check.** One preview per check: the steps as `--type`, `--select`,
`--click`, `--drag` in order, by label (`--type 'text=Quantity=5'`), plus `--dump-dom` to read the
values. Then it reads the image and the DOM and decides:

- **pass** — every `Expect` holds; quote the values seen.
- **fail** — quote what was seen against what was expected (`Grand Total 39.68, Total Lines 0.65 +
  Tax 0.03 = 0.68`). A fail without the values seen is not a result.
- **cannot check** — the preview cannot reach the state (a file upload, server push) or a step's
  control does not exist. Say which; a missing control the request asked for is a **fail**.

The verifier does not read the code and does not edit anything. When a label differs from the spec
("Qty" for "Quantity") it uses the evident control and notes it; that is not a fail.

**Result file:** `<page-name>.acceptance-result.md` beside the spec: one line per check, `C2 | fail |
seen …`, then a count. `CLICKS:` lines that read `server event` (not `ok (server)`) mean the
launcher could not run the handler: report those checks as *cannot check*, never as pass.

**Then fix.** Read each fail, find the cause in your code, fix it, re-run Step 3 and a Step 5 render.
Then a **new** verifier runs the whole spec again (a fix can break a check that passed) — this is
not optional, and your own render of the fixed state does not replace it: you are the agent the
method keeps out of judging. A fail is *fixed* only when a verifier saw it pass. At most two
verify rounds; whatever still fails goes into the final report as an open defect, with what you
tried. If you believe a fail is wrong, re-read the request: when the request supports the page, say
so in the report — do not edit the spec to make it pass.

**Without subagents**, run section 4 yourself as a separate pass after Step 5: read only the spec,
run every check as written, and record results the same way. Say in the final report that the
verification was not independent.

**Report** the result counts (pass / fail / cannot check), every assumption, and every open fail.
