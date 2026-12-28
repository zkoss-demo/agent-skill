# Acceptance spec and independent verification

Read this at the end of Step 1 when the request builds a page or changes what a page does. Not for a
request that only validates, previews or answers a question. Step 6 runs the spec.

**Why.** The defects that reached users in evaluation runs were not ones a writer missed by
carelessness: a value that stayed stale after the input it depends on changed, a message that stayed
after its cause was fixed, a rejected `0` left in a box while the totals used the old value. The
writer had checked each page, against what it had built. A check written *before* the code, from
the request alone, and run by an agent that did not write the code, does not share those
assumptions. That is the whole method: **the spec is fixed before Step 2, and someone else runs it.**

## 1. Write the spec (end of Step 1, before any markup)

**Who writes it.** A subagent, whenever your platform can start one (Claude Code: the Agent/Task
tool; others: whatever starts a fresh agent with its own context) — not you. You have already read
the request with a page in mind; a spec you write tests that page. Give it only:

- the user's request, word for word, and the mockup path if there is one;
- the Step 1 answers (pattern, static or model-driven, layout, defaults you chose);
- this file's path, with the instruction "write the acceptance spec as section 1 to 3 of this file
  describes; do not design the page".

Never give it your plan, component choices or code — the spec must not know how the page will be
built. Only on a platform with no subagents, write the spec yourself now, before Step 2, and do not edit it
after you have started the markup except to answer a question the user answered.

**Where.** `<page-name>.acceptance.md` in the current working directory, beside where the preview
image goes (`order.zul` → `./order.acceptance.md`).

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
- **A state the sample data may never show is still a check.** No rows, a name too long to fit, more
  rows than one screen: write the check when the page can reach that state for a real user, and put
  the data it needs in `Start` ("no customers", "a 60-character name"). Step 6 reaches it by
  rendering with a copy whose sample data differs, so "the sample is fixed" is never a reason to
  leave it out.
- **One behaviour per check.** A check that fails must say what is wrong without a second reading.
- **A check that expects success fills in everything a real user would**, except the one thing it
  tests: every line gets its product and quantity, every form its usual fields. "Add a line, leave
  it blank, Complete → Completed" turns a request that is silent about blank lines into a rule that
  blank lines are fine, and the page that sensibly refuses them then fails.

Then run `uv run <skill-base-dir>/scripts/check-acceptance.py <page-name>.acceptance.md` and fix what
it lists (columns, repeated ids, more than 40 checks, no *Assumptions*, a path under `src/`).
**Step 1 is not finished until it prints `ACCEPTANCE_SPEC: ok`.**

## 2. The checks every spec contains

List what the page will have, from the request, then add **every** check below that applies. These
are the defect kinds evaluation runs found most often; a spec without them misses what a writer's own
review misses.

| When the page has… | Add a check that… |
|---|---|
| a validation rule (required field, range, format, a refused action) | triggers it → the message appears at the field → corrects the input → **the message is gone** and the action now succeeds |
| a computed value (total, count, subtotal, status, summary, chart) | changes **each** input it depends on, one per check (edit, add, remove, select) → the value follows every time |
| an input the page refuses (`0`, negative, too long, out of range) | enters it → afterwards the box, the message and every value computed from it agree; no total uses a number the box no longer shows; and when the user then types a valid value, including the one the page last accepted, the message is gone |
| a filter, search or tab that narrows a list | applies it → every count, total and chart beside the list matches what is listed |
| a selection that drives other content (master-detail, a dropdown, a step, a chosen record) | switches to a **second** choice → everything that depends on the choice shows the second one; nothing kept from the first |
| a final or locked state (completed, approved, submitted, read-only) | reaches it → every field and every edit/add/remove action is locked the same way |
| an irreversible action (delete, remove, discard) | starts it → a confirmation names the target, cancel changes nothing, confirm removes exactly that target |
| a value shown in more than one place (a header and a row, a badge and a list) | changes it in one place → every other place shows the new value |
| an empty state (no rows yet, no results) | reaches it → the page says what to do, no stale figures remain |

Then add the checks the request itself states ("the Save button is disabled until…"), and one
first-paint check of what must be visible without any step.

**At most 40 checks** (the script enforces it). Step 6 renders the page once per check, so the cost of verification grows
with the count. Fill the 40 in this order:

1. One check for each row of the table above that applies, using the case most likely to break (for
   a computed value, the input that most other values depend on; for a refused input, the value the
   page writes back or empties).
2. One check for each behaviour the request states.
3. The first-paint check.
4. With room left, the other cases of those rows: the next input of a computed value, a second
   refused value, a second selection.

Never stay under the limit by putting two behaviours in one check. Leave the case out instead, and
list it under *Assumptions* as `not checked: …`.

## 3. Ask only what changes an expected result

When writing a check needs a fact the request does not give — "on a payment change, is the applied
amount kept or recalculated?" — that is a question. **Ask only those**, all at once, at most three;
each with the answer you would assume. A question whose answer changes no `Expect` cell is not
asked. With no one to ask (see *When there is no one to ask* in Step 1), write the assumption under
*Assumptions* with its reason and carry on; the final report lists them.

## 4. Verify

The spec is run in Step 6, by an agent that did not write the code:
[steps/6-verify.md](../steps/6-verify.md).
