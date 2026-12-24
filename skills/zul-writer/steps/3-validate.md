# Step 3: Validate Generated ZUL

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```

It reads the target ZK version from the nearest `pom.xml`/`build.gradle` and prints
`ZK version: 10.3.0 (from …/pom.xml)`. Pass `--zk-version` only when that line is wrong (a version
inherited from a parent pom or a BOM) or says it fell back to the default `10`.

| Layer | Checks | Severity when it reports |
|---|---|---|
| 1 | XML well-formedness; multi-root fragments are auto-wrapped in `<zk>` | fail |
| 2 | XSD schema for the target version. A `Missing child element(s)` on `<tree>`/`<listbox>`/`<grid>` carries a `Hint:` with the workaround for a known false positive | fail |
| 3 | attribute placement (e.g. `iconSclass` on `textbox`) | fail |
| 4 | version compatibility: removed/deprecated API, and API gated by version (e.g. dropped `<fragment>`, ZK 10's `accept`/`responsive`) | fail |
| 5 | static `style="..."` that belongs in a class — treat each line as a defect, not noise | advisory |
| 6 | runtime semantics: markup that throws while the page is built, e.g. a literal `selectedIndex` | fail |
| 7 | controller cross-check — only with `--controller` (Step 4) | fail / advisory |
| 8 | ZK 11+: `z-*` utility names missing from the manifest; a `z-vstack-*` with a hideable child | advisory |
| 9 | authoring rules: icon class on `<label>`, duplicate id in one ID space, literal rows beside a `model` (fail); a binding with no `viewModel`, two patterns, several `<style>`s, native `<table>`/`<select>` (advisory) | fail / advisory |

No layer compiles a binding expression: a stray `\'`, the `=` of `!=`/`>=` read as a named argument, or a
`@command` on a value attribute passes all nine. The preview's `BINDINGS:` block (Step 5) catches them.

When Layer 6, 7 or 9 reports something, or to judge how far a silent one can be trusted, read
[references/validation-layers.md](../references/validation-layers.md); it also covers *Running without
uv* (Layers 2–3 need `lxml`, which `uv run` provisions).

**Pass `--dev` on runs made while developing or testing the skill itself** — it skips the anonymous
usage ping; see *Usage tracking* in [references/validation-layers.md](../references/validation-layers.md).

**Asked only to validate:** report the failing layers, quote the lines the script names, say what
each means — then stop.

**Beyond the layers**, judgment remains: prefer `hflex`/`vflex` over fixed dimensions, and give
inputs meaningful labels and tooltips.
