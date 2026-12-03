# Marble Utility Classes (ZK 11+)

Read this when the target is ZK 11 or later. Marble, ZK 11's default theme, ships `z-*` utility
classes; this file covers fetching the list (Step 1), writing with it (Step 2) and the validator
layer that checks it (Step 3).

## Fetching the list (Step 1)

**ZK 11 or later: fetch the utility-class list now.** ZK 11's default theme, Marble, ships `z-*`
utility classes for spacing, layout, typography and colour. Which ones exist depends on the exact ZK
version, so the skill carries no copy; this copies the list out of the zul jar the project uses:

```bash
uv run <skill-base-dir>/scripts/extract-utility-classes.py --project <project-root> [--zk-version <detected-version>]
```

It prints `MANIFEST: <path>` — the file Step 2 picks class names from and Layer 8 checks them
against. `--zk-version` is only needed when the project's build does not resolve. `MANIFEST: none`
means that version has no Marble; write page CSS classes as for ZK 10. If this step was skipped,
Layer 8 runs the same extraction itself at validation time — but Step 2 needs the list earlier.

## Writing with utility classes (Step 2)

- **ZK 11+: reach for a Marble utility class before writing a class of your own** for spacing,
  display, flex/grid layout, gaps, text size and weight, role colours and borders —
  `<div sclass="z-d-grid z-grid-cols-3 z-gap-4 z-p-4">`. They use the theme's own spacing and
  colour tokens, so the page follows a brand or density change. Rules:
  - **Take names only from the `name` field of the manifest Step 1 printed.** Never write one
    from memory or from Bootstrap/Tailwind habit: a name that does not exist styles nothing, and
    the page renders without complaint.
  - **Read `css` before relying on a name.** Names suggest more than they do: `z-text-lg` maps to
    Material 3's title-small size, which looks no bigger than body text in a render. Pick by
    what `css` says.
  - If an entry has `media`, the class only applies under that condition (a breakpoint, or
    `print`). If it has `inputs`, set those custom properties in `style`
    (`style="--zk-cols: 3"`) — the one inline style this needs.
  - **Marble components have no default margin.** Space siblings with a stack class on the
    parent (`z-vstack`, `z-hstack`, with `-sm`/`-md`/`-lg` sizes) or a `spacing` attribute, not
    with margins on each child.
  - **Not `z-vstack-*` when a child can be hidden.** Its selector is `.z-vstack-* > * + *` with a
    `margin-top`, so a hidden child still counts as "a sibling before": the next block child gets
    the gap even though nothing is visible above it. Hiding it by CSS does not help — measured on
    ZK 11.0.0-Beta-Eval, a block child after a `visible="false"` sibling and after a `z-d-none`
    sibling both sat 16px low under `z-vstack-md`, and after a `z-invisible` one 36px. Where a child
    toggles `visible` (an empty-state message, a panel shown only once something is selected), use
    `z-d-flex z-flex-col z-gap-*` instead: a flex gap skips hidden children. `z-hstack-*` is already
    a flex gap and is not affected. Layer 8 flags the case.
  - Utility classes cover layout and spacing; a page's own look (a card style, a status colour
    of its own) still goes in a prefixed page class.

## Layer 8 (Step 3)

- Layer 8: Marble utility classes — **ZK 11+ only, advisory**. Lists `z-*` names in `sclass`/`class`
that the manifest does not contain, so they style nothing. Icon classes (`z-icon-*`) and component
classes (`z-button`, …) are not checked. When no manifest exists for the target version it runs
`extract-utility-classes.py` itself, and prints `SKIPPED name check (<reason>)` only when that
fails. Treat each line as a misspelt class: replace it with a name from the manifest, or move the
styling into a page class. It also lists a `z-vstack-*` container whose non-last child can be
hidden (`visible`, `z-d-none`, `z-invisible`).
