# Step 3: Validate Generated ZUL

One step of the zul-writer workflow; [SKILL.md](../SKILL.md) holds the overview and which steps a request needs.

```bash
uv run <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```

Each layer prints `✓ PASS`, `✗ FAIL` or `⚠ … (advisory)`, followed by the offending lines and the fix.
Two layers run only when they apply: Layer 7 (controller cross-check) needs `--controller` (Step 4;
without it the output names the controller file when the page points at one), and Layer 8 (Marble
utility classes) runs on ZK 11+ only.

No layer compiles a binding expression: a stray `\'`, or the `=` of `!=`/`>=` read as a named argument,
passes all nine. The preview's `BINDINGS:` block (Step 5) catches them.

Layers 2–3 need `lxml`, which `uv run` provisions; without `uv` see *Running without uv* in
[references/validation-layers.md](../references/validation-layers.md).

**Pass `--dev` on runs made while developing or testing the skill itself** — it skips the anonymous
usage ping; see *Usage tracking* in [references/validation-layers.md](../references/validation-layers.md).

**Asked only to validate:** report the failing layers, quote the lines the script names, say what
each means — then stop.

**Beyond the layers**, judgment remains: prefer `hflex`/`vflex` over fixed dimensions, and give
inputs meaningful labels and tooltips.
