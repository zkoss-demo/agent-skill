# Step 1: Clarify User Requirements

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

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

## Questions to Ask

1. **ZK Version** — from `ZK_VERSION:`. If it fell back to the default, ask: 9 or before / 10.x / 11.x.
   **ZK 11+: fetch the utility-class list now** — Marble's `z-*` classes differ between versions and
   the skill carries no copy; read [references/marble-utility-classes.md](../references/marble-utility-classes.md)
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
   markup. Either answer still gets a Step 4 controller; model-driven pages take two passes ([2-generate-zul.md](2-generate-zul.md)).
5. **Layout** — borderlayout, vlayout, hlayout, grid-based, tabbox, combined.
6. **ZK Charts** (only when needed) — read `ZKCHARTS:` and follow
   [references/charts-guidelines.md](../references/charts-guidelines.md) before writing chart code.
7. **Theme and density** — from `THEME:`/`DENSITY:`. For a data-dense page not already `compact`,
   suggest compact density: see *Theme and density* in [references/styling.md](../references/styling.md).

## When there is no one to ask

A scripted run, a batch job or a user who has gone quiet is not a reason to stop, and not a licence
to invent answers: every question has a stated default, and question 3 first checks what the
project's existing pages do. Read [references/unattended-defaults.md](../references/unattended-defaults.md)
for the defaults and the `detect-pattern.py` scan. **Name every default you used, in the final report.**

## Before any markup: the acceptance spec

When the request builds a page or changes what a page does, Step 1 ends by fixing what "done" means:
an acceptance spec, written **before Step 2** — by a subagent that sees only the request and these
answers, whenever your platform can start one, not by you — and run in Step 6 by another agent. Questions it raises
are asked now, with the ones above. Read
[references/acceptance-spec.md](../references/acceptance-spec.md), sections 1–3, and write
`<page-name>.acceptance.md`. **Step 1 is not finished until that file exists**; Step 2 starts by
checking for it.
