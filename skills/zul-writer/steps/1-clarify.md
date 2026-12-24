# Step 1: Clarify User Requirements

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

Ask only what is still open. A version in `pom.xml`, a pattern visible in the markup, a layout
described in the prompt — re-asking those reads as though you did not look. **A script decides which
questions remain; you do not pick them yourself.**

## Questions to Ask

First read the request for what it already says, then pass each answer it states as a flag:

```bash
uv run <skill-base-dir>/scripts/clarify.py <project-root | page.zul> \
    [--purpose form|list|dashboard|dialog|master-detail|search|other] [--pattern mvc|mvvm] \
    [--data static|model] [--layout borderlayout|vlayout|hlayout|grid|tabbox|combined] \
    [--charts] [--dense]
```

Pass only what the request actually states: `--pattern` only when the user names one, `--charts`
when the page needs a chart, `--dense` for a data-dense page. The script reads the project facts
itself (ZK version, edition, theme, density, the project's and the page's pattern — through
`inspect-project.py`, which you can still run for the full fact list) and prints JSON:

- `answered` — settled, with where each answer came from. Do not ask these.
- `ask` — the questions still open, each with 2–4 options and a short header, ready to hand to your
  question tool as they stand (Claude Code: AskUserQuestion, at most 4 per call — split a longer list).
  Do not reword the options or add "(Recommended)": MVC and MVVM are offered with equal weight on purpose.
- `notes` — follow-ups to act on now, e.g. fetching ZK 11's utility-class list
  ([references/marble-utility-classes.md](../references/marble-utility-classes.md), *Fetching the list*)
  or reading [references/charts-guidelines.md](../references/charts-guidelines.md) before chart code.

What the answers mean for the page:

- **MVC or MVVM** — MVC applies a Composer (`apply="com.foo.MyComposer"`); MVVM sets a ViewModel
  (`viewModel="@id('vm') @init('com.foo.MyVM')"`) and uses `@load`/`@bind`/`@command`. Either
  controller governs its component and every descendant. **Write one pattern per page**: a mixed
  page has no single answer to "where does this value come from", which extraction and the Step 5
  review both depend on. If the user asks for both, ask which one the page's data should follow.
- **Static or model-driven** — this decides where *data* lives, as MVC/MVVM decides where
  *behaviour* lives. A component gets its rows from one source: setting a model silently discards
  rows written in the markup. Either answer still gets a Step 4 controller; model-driven pages take
  two passes ([2-generate-zul.md](2-generate-zul.md)).
- **Density** — see *Theme and density* in [references/styling.md](../references/styling.md).

## When there is no one to ask

A scripted run, a batch job or a user who has gone quiet is not a reason to stop, and not a licence
to invent answers: run `clarify.py` with `--unattended`. It asks nothing; every open question takes
its default and is listed under `defaults_used`, and purpose and layout, which have no default, are
listed under `unresolved` for you to settle from the request. [references/unattended-defaults.md](../references/unattended-defaults.md)
says why each default is what it is. **Name every default you used, in the final report.**

## Before any markup: the acceptance spec

When the request builds a page or changes what a page does, Step 1 ends by fixing what "done" means:
an acceptance spec, written **before Step 2** — by a subagent that sees only the request and these
answers, whenever your platform can start one, not by you — and run in Step 6 by another agent. Questions it raises
are asked now, with the ones above. Read
[references/acceptance-spec.md](../references/acceptance-spec.md), sections 1–3, and write
`<page-name>.acceptance.md`. **Step 1 is not finished until that file exists**; Step 2 starts by
checking for it.
