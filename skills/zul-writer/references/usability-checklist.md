# Usability checklist: what no measurement covers

Step 5 ([steps/5-preview-review.md](../steps/5-preview-review.md)) reads every render against this list before it stops. Each item is a usability
defect that judges of the rendered page flagged on real pages; the preview measures only some of
them (named below), so the rest is read from the renders. Step 5 keeps one line per item; this
file holds the reasons, the ZK way to do each, and what was observed.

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

The preview measures part of this list — `cut-rows`, `cell-ellipsis`, `empty-fill`, `small-target`, `popup-covers`, `click-blocked`, `feedback-far` and `flat-buttons` in `LAYOUT:`, and a main action below the first screen as `below-fold`
(rule table in [preview-guidelines.md](preview-guidelines.md)); the rest is yours
to read from the renders.

- **Button hierarchy**: one primary action per view; secondary and destructive actions look different,
  never every button in the primary style. A `flat-buttons` line means those buttons are all in the
  primary style — with no main action among them, they all take a variant. On ZK 11 use the theme's button variants
  (*Button variants* in [styling.md](styling.md)); before 11, an `sclass` of yours.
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
  amounts align right in the cell and in their input (a page class with `text-align: right`, or `z-text-end` on ZK 11+) under a
  right-aligned header, and a time from more than one place names its time zone.
- **Clickable items** (rows, links, cards, empty slots) look clickable before the pointer reaches
  them — a chevron on a row that opens details, a "+" or "Book" hint in a free slot, link styling;
  a cursor or a hover tint alone is found only by trial, and judges of the static render flagged it
  on three pages. A small
  control (toggle, icon button) is at least 24×24 px and does not overlap another click target.
- **The selection stays findable**: when a collapse, filter or page change hides the selected item,
  show where it is (expand to it, mark its collapsed parent) or clear the selection and its details.
