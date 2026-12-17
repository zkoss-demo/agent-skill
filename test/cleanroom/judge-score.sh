#!/usr/bin/env bash
# One judging session on screenshots only, in a fresh empty directory.
#
#   ./test/cleanroom/judge-score.sh <impeccable|criteria> <scenario.md> <shots-dir> <out.json> [criteria.md]
#
# impeccable: scores Nielsen's 10 heuristics (0-4) and lists P0-P3 findings with
#             the impeccable critique rubric, within the scope of the request:
#             features it does not ask for are suggestions, not deductions (D17).
# criteria:   judges the screen items (V) of the scenario's acceptance criteria.
#
# MOCKUP=<path> names the mockup the page was built from. criteria mode compares the
# page with it (layout, component kinds, label text; never visual style); impeccable
# mode does not get it and judges the page on its own.
#
# The judge never sees code, the transcript or which arm made the page: the
# screenshots are copied under random names, and each call is a new session.
set -euo pipefail

MODE="${1:?usage: judge-score.sh <impeccable|criteria> <scenario.md> <shots-dir> <out.json> [criteria.md]}"
SCENARIO="$2"; SHOTS="$3"; OUT="$4"; CRITERIA="${5:-}"
IMPECCABLE="$HOME/.claude/skills/impeccable/reference"
MOCKUP="${MOCKUP:-}"
CONFIG_DIR="$HOME/Documents/workspace/zul-writer-cleanroom/.claude-config"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/judge.XXXXXX")"

mkdir -p "$WORK/shots"
grep -v '^<!-- pattern:' "$SCENARIO" > "$WORK/PAGE-PURPOSE.md"
# Keep the step order and name the functional script recorded; add a random
# tail so file names carry nothing from the run that made them.
for f in $(ls "$SHOTS"/*.png | sort); do
  cp "$f" "$WORK/shots/$(basename "$f" .png)-$(openssl rand -hex 3).png"
done
# The Read tool cannot list a folder, so the prompt names every screenshot.
SHOT_LIST="$(cd "$WORK" && ls shots/*.png | sort | tr '\n' ' ')"

if [ "$MODE" = impeccable ]; then
  # The heuristic guide, plus the severity scale that critique.md keeps.
  { cat "$IMPECCABLE/critique-rubric.md"; echo
    awk '/^#### Issue Severity/,/^Rule of thumb/' "$IMPECCABLE/critique.md"; } > "$WORK/rubric.md"
  PROMPT='You are reviewing the design and usability of one business web page from screenshots only.
Files: PAGE-PURPOSE.md says what the page is for and who uses it; shots/*.png show the page at 1366x768,
first its initial state, then states reached by using it; rubric.md is the scoring rubric.
The screenshots, in order: '"$SHOT_LIST"'
Read the "Heuristics Scoring Guide" in rubric.md and score each of the 10 Nielsen heuristics from 0 to 4.
Use null only where the rubric allows a heuristic to be not applicable to this kind of page; if a defect in the
page keeps you from seeing how it would do on a heuristic, that is not "not applicable": score what you see. Then list every design or usability
defect you can see as its own finding with severity P0-P3 as defined at the end of rubric.md.
Judge only what the screenshots show; do not guess at behaviour you cannot see.
Scope: judge the page against what PAGE-PURPOSE.md asks for. A feature it does not ask for (for example bulk
selection, automatic allocation, sorting, undo, help text or tooltips) is not a defect: its absence must not
lower any heuristic score and is not a finding. List such ideas under "suggestions" instead. How the requested
features are presented (their states, messages, layout and wording) is fully in scope.
Reply with ONLY a JSON object, no prose, in this shape:
{"heuristics":[{"n":1,"name":"...","score":0,"reason":"..."}],
 "findings":[{"id":"F1","severity":"P1","heuristic":1,"location":"...","problem":"..."}],
 "suggestions":["..."]}'
else
  [ -f "$CRITERIA" ] || { echo "criteria mode needs criteria.md" >&2; exit 1; }
  grep -E '^\| V[0-9]+ ' "$CRITERIA" > "$WORK/screen-items.md"
  PROMPT='You are checking one business web page against acceptance items, from screenshots only.
Files: PAGE-PURPOSE.md is the request the page was built from; shots/*.png show the page at 1366x768;
screen-items.md lists the screen items (in Chinese) to check.
The screenshots, in order: '"$SHOT_LIST"'
For each item decide pass or fail from what the screenshots show. If no screenshot shows enough to decide,
answer "untestable". Reply with ONLY a JSON object, no prose:
{"items":[{"id":"V1","verdict":"pass|fail|untestable","reason":"..."}]}'
fi

if [ -n "$MOCKUP" ]; then
  [ -f "$MOCKUP" ] || { echo "no such mockup: $MOCKUP" >&2; exit 1; }
  if [ "$MODE" = criteria ]; then
    cp "$MOCKUP" "$WORK/mockup.png"
    PROMPT="$PROMPT
mockup.png is the mockup the page was built from. For each item, compare the page with it on layout, component kinds
and label text. Ignore visual style: colours, fonts, spacing and icons are not part of any item."
  else
    PROMPT="PAGE-PURPOSE.md may mention a mockup that you do not have; judge the page on its own.
$PROMPT"
  fi
fi

cd "$WORK"
env -i HOME="$HOME" USER="$USER" PATH="$HOME/.local/bin:/usr/bin:/bin" LANG=en_US.UTF-8 \
  CLAUDE_CONFIG_DIR="$CONFIG_DIR" DO_NOT_TRACK=1 \
  claude -p "$PROMPT" --model claude-opus-5-5 --tools Read --output-format json \
    --strict-mcp-config --mcp-config '{"mcpServers":{}}' > "$WORK/raw.json"

python3 - "$WORK/raw.json" "$OUT" "$MODE" "$WORK" <<'PY'
import json, re, sys
raw, out, mode, work = sys.argv[1:]
res = json.load(open(raw))
text = res.get("result", "")
m = re.search(r"\{.*\}", text, re.S)
data = json.loads(m.group(0))
data["_work_dir"] = work
data["_judge_cost_usd"] = res.get("total_cost_usd")
if mode == "impeccable":
    scored = [h["score"] for h in data["heuristics"] if h.get("score") is not None]
    total, maximum = sum(scored), 4 * len(scored)
    if not maximum:
        sys.exit(f"judge returned no scores; see {raw}")
    data["score"] = total
    data["max"] = maximum  # 40 unless the judge marked a heuristic not applicable
    data["by_severity"] = {s: sum(f["severity"] == s for f in data["findings"]) for s in ("P0", "P1", "P2", "P3")}
json.dump(data, open(out, "w"), ensure_ascii=False, indent=2)
print(json.dumps({k: v for k, v in data.items() if k in ("score", "max", "by_severity")} or
                 [(i["id"], i["verdict"]) for i in data["items"]], ensure_ascii=False))
PY
