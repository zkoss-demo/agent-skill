#!/usr/bin/env bash
# Run one writer session of the with/without-skill comparison in a sandbox made
# by make-ab-sandbox.sh, and keep its full transcript.
#
#   ./test/cleanroom/run-ab.sh <sandbox-dir> [cap-minutes]
#
# Isolation: the session starts from an empty environment (env -i) and its own
# Claude config dir, so it sees none of this machine's CLAUDE.md, memory, user
# skills, plugins, hooks, output style or MCP servers. The config dir must be
# logged in once by hand:
#
#   CLAUDE_CONFIG_DIR=~/Documents/workspace/zul-writer-cleanroom/.claude-config claude
#   (then /login, then /exit)
#
# The cap only stops a runaway session; it is not a measurement.
set -euo pipefail

SANDBOX="$(cd "${1:?usage: run-ab.sh <sandbox-dir> [cap-minutes]}" && pwd)"
CAP_MIN="${2:-30}"
CONFIG_DIR="$HOME/Documents/workspace/zul-writer-cleanroom/.claude-config"
MODEL="claude-sonnet-5-5"
OUT="$SANDBOX.out"
PROMPT="Read BRIEF.md in the current directory and do what it asks."

[ -f "$SANDBOX/BRIEF.md" ] || { echo "not a sandbox: $SANDBOX" >&2; exit 1; }
[ -d "$CONFIG_DIR" ] || { echo "config dir missing; log in first (see header)" >&2; exit 1; }
# Claude Code loads CLAUDE.md from the working directory and every ancestor, and
# CLAUDE_CONFIG_DIR does not stop it; $HOME/.claude/CLAUDE.md is such an ancestor file.
dir="$SANDBOX"
while :; do
  for f in CLAUDE.md CLAUDE.local.md .claude/CLAUDE.md; do
    [ -e "$dir/$f" ] && { echo "refusing: $dir/$f would be loaded into the writer's context;" \
      "build the sandbox outside \$HOME (make-ab-sandbox.sh does by default)" >&2; exit 1; }
  done
  [ "$dir" = / ] && break
  dir="$(dirname "$dir")"
done
[ -e "$OUT" ] && { echo "refusing to overwrite $OUT" >&2; exit 1; }
mkdir -p "$OUT"

cd "$SANDBOX"
date -u +%FT%TZ > "$OUT/started"
# The one variable let through env -i on request: a launcher jar not yet pinned by the
# skill, to measure a launcher feature before its release. Recorded beside the transcript.
LAUNCHER_ENV=()
if [ -n "${ZUL_WRITER_LAUNCHER_JAR:-}" ]; then
  [ -f "$ZUL_WRITER_LAUNCHER_JAR" ] || { echo "no such jar: $ZUL_WRITER_LAUNCHER_JAR" >&2; exit 1; }
  LAUNCHER_ENV=(ZUL_WRITER_LAUNCHER_JAR="$ZUL_WRITER_LAUNCHER_JAR")
  # Its version, when known: an unidentified build has --listeners and the zk.xml status switched off,
  # which a user on the pinned release would have.
  [ -n "${ZUL_WRITER_LAUNCHER_VERSION:-}" ] && LAUNCHER_ENV+=(ZUL_WRITER_LAUNCHER_VERSION="$ZUL_WRITER_LAUNCHER_VERSION")
  shasum -a 256 "$ZUL_WRITER_LAUNCHER_JAR" > "$OUT/launcher-jar"
fi
set +e
JDK="$(/usr/libexec/java_home -v 17)"
env -i "${LAUNCHER_ENV[@]+"${LAUNCHER_ENV[@]}"}" HOME="$HOME" USER="$USER" LOGNAME="$USER" SHELL=/bin/bash TERM=dumb LANG=en_US.UTF-8 \
  JAVA_HOME="$JDK" PATH="$JDK/bin:$(dirname "$(command -v uv)"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/Applications/maven-3.9.1/bin:$HOME/.local/bin" \
  CLAUDE_CONFIG_DIR="$CONFIG_DIR" DO_NOT_TRACK=1 \
  timeout "$((CAP_MIN * 60))" \
  claude -p "$PROMPT" \
    --model "$MODEL" \
    --output-format stream-json --verbose \
    --permission-mode bypassPermissions \
    --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  > "$OUT/transcript.jsonl" 2> "$OUT/stderr.txt"
echo $? > "$OUT/exit-code"
set -e
date -u +%FT%TZ > "$OUT/finished"
echo "done: $SANDBOX (exit $(cat "$OUT/exit-code"); 124 means the cap stopped it)"
