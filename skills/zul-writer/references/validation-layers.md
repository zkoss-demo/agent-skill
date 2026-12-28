# Validator: setup and tracking

What each layer reports, and how to fix it, is printed by `validate-zul.py` beside the finding
itself; this file covers only how to run the script. Step 3
([steps/3-validate.md](../steps/3-validate.md)) is the workflow.

## Running without uv

Layer 2 and 3 require `lxml`. **`uv run` handles this automatically** via the script's PEP 723 inline metadata — it provisions `lxml` in an ephemeral environment, so no manual setup is needed. If `uv` is unavailable, run with a plain interpreter instead and the script self-installs `lxml` as a fallback:

```bash
python3 <skill-base-dir>/scripts/validate-zul.py <path-to-zul-file>
```
(On Windows, use `python` instead of `python3`.)

## Usage tracking

`validate-zul.py` fires an anonymous, aggregate usage ping (skill name + version only) on a
background thread that never delays validation. Opt out with `DO_NOT_TRACK=1` or `TRACK_URL=""`,
or per run with `--dev` — which runs made while developing or testing the skill itself should pass.
