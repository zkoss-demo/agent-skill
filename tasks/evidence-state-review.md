# Evidence: rows-out-of-view, DISABLED, EMPTY

## Files changed (not committed, not staged)
- skills/zul-writer/scripts/preview/js/layout-audit.js: new rule 6 `rows-out-of-view`, placed before `clipped-text` so it can claim the cut rows
- skills/zul-writer/scripts/preview/js/disabled.js (new), js/empty.js (new): widget-tree walks, same shape as state.js / hidden.js
- skills/zul-writer/scripts/preview/findings.py: DISABLED_JS/EMPTY_JS, caps, emit_disabled, emit_empty
- skills/zul-writer/scripts/preview/capture.py: two more suppressed evaluates in _measure (state["disabled"], state["empty"])
- skills/zul-writer/scripts/preview/cli.py: emit_disabled / emit_empty right after emit_hidden
- skills/zul-writer/scripts/preview/report.py: report keys `disabled` and `empty` (same null/empty rule as `hidden`)
- skills/zul-writer/SKILL.md, skills/zul-writer/references/preview-guidelines.md: one LAYOUT table row each for rows-out-of-view (no DISABLED/EMPTY guidance)
- test/run-preview-tests.py: A31 (rows-out-of-view positive + negative), A32 (DISABLED, EMPTY, order, JSON report, golden page prints neither)
- New fixtures in zulwriter-showcase/src/main/webapp/preview-fixtures/: layout-rows-out-of-view.zul, layout-long-list-scrolls.zul, disabled-and-empty.zul (literal rows, no controller)

## Test commands and results (measured)
The preview tests spawn preview-zul.py with sys.executable, so playwright must be in that interpreter; plain `uv run test/run-preview-tests.py` fails every render with `No module named 'playwright'` (43 of 45 failed that way before any behaviour was tested). Used:

    ZUL_WRITER_LAUNCHER_JAR=~/.cache/zul-writer/launcher/2.0.0/zk-preview-launcher.jar uv run --with playwright test/run-preview-tests.py

- Before my behaviour change (45 checks, run while I was still editing, so only roughly a baseline): 45 checks | 0 failed
- After: 47 checks | 0 failed (A31 and A32 ok)
- `uv run test/run-regression.py`: Checked 45 files | 0 regression(s), 0 stale, 0 orphan(s), 3 still quarantined. With plain python3 it reports 34 regressions (validator dependency missing); unrelated to this change.
- `python3 test/run-version-consistency.py`: every version site agrees (3.2.0, no bump).
- No skip counter exists in these runners; nothing was skipped.

## rows-out-of-view threshold
Fires when: body scrollHeight > clientHeight + 1, AND offsetWidth - clientWidth = 0 (no scrollbar drawn), AND 1 to 2 rows lie outside the body (MAX_UNNOTICED_CUT_ROWS = 2).
Why 2: the measured case loses 1 row of 3 and reads as a complete list; a list that loses more rows looks scrollable (rows run off the edge). Caveat: 2 is a judgement from that one measured case, not a fitted value. Calibration check (measured): rendered over the 9 showcase pages, 31 fixtures (incl. my 3) and test/valid/*.zul; the only finding was layout-rows-out-of-view.zul's listbox#shortCut, and the 12-row long-list fixture (10 rows cut) does not fire. No existing page sat near the threshold, so this confirms "no false positives" but does not pin 2 against 3.
Classic (drawn) scrollbars never fire, by design: the scrollbar announces the missing rows.
Duplicate noise: the cut rows' text also measured as `clipped-text` (e.g. `listcell[label="Payment three"] | text needs 18px, box is 10px`). When rows-out-of-view fires it claims the cut rows' contents so that is not printed twice. Pre-existing and left alone: for a long scrolling list (not firing) clipped-text still prints one line per cut cell, with negative box sizes (see layout-long-list-scrolls.zul).

## Real page check (copy of pilot-S4-A in the scratchpad; original untouched)
Command: uv run <repo>/skills/zul-writer/scripts/preview-zul.py --run-controllers --width 1366 --height 768 src/main/webapp/payment-allocation.zul

### With @Init preselecting "Cedar Logistics Inc." (3 payments)
```
LAYOUT: 2 findings
  - zero-size        | div.z-d-flex | 1116x0 with 2 children
  - rows-out-of-view | listbox#paymentList | 2 of 3 rows in view; no scrollbar drawn
DISABLED: 1 control(s) disabled at first paint
  - button#allocateBtn | label="Allocate"
```
### With the original VM (no preselect)
```
LAYOUT: 1 findings
  - zero-size | div.z-d-flex | 1116x0 with 2 children
DISABLED: 1 control(s) disabled at first paint
  - button#allocateBtn | label="Allocate"
EMPTY: 2 grid/listbox/tree with no rows at first paint
  - listbox#paymentList | emptyMessage="No payments to allocate"
  - listbox#invoiceList | emptyMessage="No open invoices"
```
(HIDDEN decimalbox lines omitted from this excerpt; full outputs: /private/tmp/claude-501/-Users-hawk-Documents-workspace-AI-agent-skill/2aa786b5-1a86-4bb2-b313-12bcc1a6947d/scratchpad/real/preselect.txt and original.txt.)
The JSON report of the original run carries disabled.items = [button#allocateBtn, "Allocate"] and empty.items = [paymentList, invoiceList with their messages].

## cc_review.py --diff HEAD
ACT=1 (CC08-EMPTY-CATCH in disabled.js `prop`), WARN=35, INFO=0, measured before the final line-wrap fix. The empty catch copies the `catch (e) {}` idiom of state.js/hidden.js (a failing getter must read as absent); brace-less one-line ifs, multi-declaration lines and the 40/0.5 literals also match the surrounding files and were kept. Fixed: the one 101-char line in layout-audit.js.

## Notes
- DISABLED skips controls inside a hidden pane (HIDDEN already lists those); a design choice, easy to flip.
- An EMPTY line for a component with no id carries only the tag (`listbox`).
