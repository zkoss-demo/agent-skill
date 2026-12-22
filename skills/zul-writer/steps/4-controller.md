# Step 4: Generate Controller Class

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

ViewModel for MVVM, Composer for MVC, following
[references/controller-guidelines.md](../references/controller-guidelines.md) and the templates
[assets/MyComposer.java](../assets/MyComposer.java) / [assets/MyViewModel.java](../assets/MyViewModel.java).
For Kanban boards, dashboards and complete examples see
[references/use-case-guidelines.md](../references/use-case-guidelines.md).

**Generate it for a static-data page too.** The page will still have to *do* something, and how a
Composer wires a component and listens for its event, or how a ViewModel declares a `@Command` and
the ZUL invokes it, is the ZK-specific part a developer cannot guess. Include at least one working
handler on something the page really has — the Save button, the row selection, the search box.

**Behaviour now, data later.** On a model-driven page the data stays in the markup until Step 5 has
settled the layout — no `setModel()`, no getter backing a bound `model` yet — except a chart's. See
*Step 4 on a model-driven page* in [references/model-driven-pages.md](../references/model-driven-pages.md).

**Read *MVVM binding pitfalls* and *A tree model's root is not a row* in
[references/controller-guidelines.md](../references/controller-guidelines.md) before writing a
ViewModel** — each broke a running page that every check passed: take a typed value from the
component (`v=self.value` or a bound property), never from the event; every extra `@command` argument
has a key other than `value`; notify the property the expression reads, and a computed getter with
its source; a dropdown repeated per row gets its own model; a tree's visible top item is a child of
the model's root.

**Cross-check the wiring against the ZUL before you finish** — Layer 7:

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul> --controller <path-to-controller>
```

It reports what nothing else in this workflow can see: a `@Wire` field typed as a different
component than the id it names, or naming an id no component declares (both leave the field null:
`NullPointerException` on first use), an `@command('x')` the ViewModel has no command for, a
`doAfterCompose` that never calls `super`, and a controller with no handler at all. **A silent
Layer 7 is not a guarantee of correct wiring.**

**Then confirm it on the rendered page**: add `--listeners` in Step 5 to list what every component's
events reach, with the ones that can never run first. See *Event listeners* in
[references/preview-guidelines.md](../references/preview-guidelines.md).
