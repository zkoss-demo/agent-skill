#!/usr/bin/env bash
# Build one sandbox for the with/without-skill comparison (A = skill, B = baseline).
#
#   ./test/cleanroom/make-ab-sandbox.sh <scenario.md> <A|B> <run-name>
#
# Both arms get the same project plumbing and the same BRIEF.md, byte for byte
# apart from the root path and one opening line in A that names the skill. The
# other difference is .claude/skills/zul-writer, present in A and absent in B.
# Naming the skill keeps triggering out of the measurement: the comparison is
# what the skill changes once it is used.
#
# No arm can run a server: the jetty plugin is removed from the pom, because the
# enterprise users this models deploy to Tomcat and cannot preview a page
# locally. Arm A can still render through the skill's own preview script, which
# is part of what the skill offers.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SHOWCASE="$REPO/zulwriter-showcase"
SCENARIO="${1:?usage: make-ab-sandbox.sh <scenario.md> <A|B> <run-name>}"
ARM="${2:?arm must be A or B}"
RUN_NAME="${3:?run name required}"
# Outside $HOME on purpose: Claude Code reads CLAUDE.md from every ancestor of the working
# directory, and $HOME/.claude/CLAUDE.md is one of them, so a sandbox under $HOME hands the
# writer this machine's personal instructions whatever CLAUDE_CONFIG_DIR says (measured
# 2026-12-17: writers called withjdk.sh and answered in Chinese). run-ab.sh refuses such a sandbox.
# AB_SANDBOX_PARENT moves the run directories elsewhere (the improvement loop uses .../loop).
ROOT="${AB_SANDBOX_PARENT:-${CLEANROOM_ROOT:-/Users/Shared/zul-writer-cleanroom}/ab}/$RUN_NAME"
# The skill release under test.
SKILL_REF="${SKILL_REF:-v3.3.3}"
SKILL_VERSION="${SKILL_VERSION:-3.3.3}"

[ -f "$SCENARIO" ] || { echo "no such scenario: $SCENARIO" >&2; exit 1; }
case "$ARM" in A|B) ;; *) echo "arm must be A or B" >&2; exit 1 ;; esac
# mkdir without -p is the existence check: two runs given the same name in the same second (the
# loop names runs <case>-<timestamp>) used to both pass a separate [ -e ] test and unpack two skill
# releases into one sandbox.
mkdir -p "$(dirname "$ROOT")"
mkdir "$ROOT" 2>/dev/null || { echo "refusing to overwrite existing sandbox: $ROOT" >&2; exit 1; }

PATTERN="$(sed -nE 's/^<!-- pattern: (MVC|MVVM) -->$/\1/p' "$SCENARIO")"
[ -n "$PATTERN" ] || { echo "scenario lacks a '<!-- pattern: MVC|MVVM -->' line" >&2; exit 1; }
if [ "$PATTERN" = MVVM ]; then
  PATTERN_TEXT="MVVM — a ViewModel bound from the page"
else
  PATTERN_TEXT="MVC — a Composer (SelectorComposer) applied to the page"
fi

mkdir -p "$ROOT"/src/main/webapp/WEB-INF "$ROOT"/src/main/java/erp

# Same pom for both arms: neutral project name, ZK 11.0.0 Beta, jetty plugin removed.
python3 - "$SHOWCASE/pom.xml" "$ROOT/pom.xml" <<'PY'
import re, sys
src, dst = sys.argv[1], sys.argv[2]
pom = open(src, encoding="utf-8").read()
pom = re.sub(r"\s*<plugin>(?:(?!</plugin>).)*jetty-maven-plugin.*?</plugin>", "", pom, flags=re.S)
pom = pom.replace("<artifactId>zulwriter-showcase</artifactId>", "<artifactId>erp-ui</artifactId>", 1)
pom = pom.replace("zul writer showcase", "ERP UI")
pom, n = re.subn(r"^(\s*)<zk.version>[^<]+</zk.version>", r"\1<zk.version>11.0.0-Beta-Eval</zk.version>", pom, flags=re.M)
assert n == 1, "expected one active <zk.version>"
assert "jetty" not in pom and "zulwriter" not in pom.lower() and "zul writer" not in pom.lower()
open(dst, "w", encoding="utf-8").write(pom)
PY
cp "$SHOWCASE/src/main/webapp/WEB-INF/web.xml" "$ROOT/src/main/webapp/WEB-INF/web.xml"
cp "$SHOWCASE/src/main/webapp/WEB-INF/zk.xml"  "$ROOT/src/main/webapp/WEB-INF/zk.xml"

if [ "$ARM" = A ]; then
  mkdir -p "$ROOT/.claude/skills"
  # A copy taken from a fixed commit, never the working tree or a symlink: the
  # skill is edited while the comparison runs, and every A run must get the
  # same release.
  git -C "$REPO" archive --prefix=zul-writer/ "$SKILL_REF:skills/zul-writer" | tar -x -C "$ROOT/.claude/skills"
  got="$(sed -nE 's/^  version: "([^"]+)"$/\1/p' "$ROOT/.claude/skills/zul-writer/SKILL.md")"
  [ "$got" = "$SKILL_VERSION" ] || { echo "skill at $SKILL_REF is $got, want $SKILL_VERSION" >&2; exit 1; }
  # Recorded beside the sandbox, not in it, so the two arms' trees stay alike.
  echo "$(git -C "$REPO" rev-parse "$SKILL_REF^{commit}") $got" > "$ROOT.skill-ref"
fi

# A mockup beside the scenario is part of the request: the writer reads it from the project root.
MOCKUP_SRC="$(dirname "$SCENARIO")/mockup.png"
[ -f "$MOCKUP_SRC" ] && cp "$MOCKUP_SRC" "$ROOT/mockup.png"

{
  if [ "$ARM" = A ]; then
    printf 'Use the zul-writer skill for this task.\n\n'
  fi
  grep -v '^<!-- pattern:' "$SCENARIO"
  cat <<EOF

---

## Technical setting

- ZK Framework **11.0.0 Beta** (see \`pom.xml\`). Java package \`erp\`.
- Pattern: **$PATTERN_TEXT**.
- There is no database yet. Put the sample data in Java classes.
- Users work on 1366×768 laptops and larger screens.
- Project root: \`$ROOT\`. Put the page in \`src/main/webapp/\` and the Java classes in \`src/main/java/erp/\`.
- The project builds with \`mvn -o compile\`. It is deployed to the company's Tomcat; there is no server in this project.

When you are done, report the absolute paths of the page and the Java classes.
EOF
} > "$ROOT/BRIEF.md"

echo "sandbox ready: $ROOT (arm $ARM, $PATTERN)"
echo "skill files: $(find "$ROOT" -name SKILL.md | wc -l | tr -d ' ') (A must be 1, B must be 0)"
echo "jetty in pom: $(grep -c jetty "$ROOT/pom.xml" || true) (must be 0)"
