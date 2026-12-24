# Step 3: Validate Generated ZUL

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```

It reads the target ZK version from the nearest `pom.xml`/`build.gradle` and prints
`ZK version: 10.3.0 (from …/pom.xml)`. Pass `--zk-version` only when that line is wrong (a version
inherited from a parent pom or a BOM) or says it fell back to the default `10`.

Each layer prints `✓ PASS`, `✗ FAIL` or `⚠ … (advisory)`, followed by the offending lines and the fix.
Two layers run only when they apply, and a layer that did not run prints nothing: Layer 7 (controller
cross-check) needs `--controller` (Step 4), and Layer 8 (Marble utility classes) runs on ZK 11+ only.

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
