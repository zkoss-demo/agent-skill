#!/usr/bin/env bash
# Build the judging copy of one writer's delivery and start it on jetty.
#
#   ./test/cleanroom/judge-env.sh <sandbox-dir> <port>
#
# The writer's project is copied to <sandbox>.judge (without .claude, so arm A
# and arm B are judged from the same kind of tree), any jetty plugin the writer
# may have added is replaced by one fixed plugin, and jetty runs in the
# foreground with its log in <sandbox>.judge/server.log. Pages are served at
# http://localhost:<port>/erp-ui/<path under src/main/webapp>.
set -euo pipefail

SANDBOX="$(cd "${1:?usage: judge-env.sh <sandbox-dir> <port>}" && pwd)"
PORT="${2:?port required}"
JUDGE="$SANDBOX.judge"

[ -e "$JUDGE" ] && { echo "refusing to overwrite $JUDGE" >&2; exit 1; }
mkdir -p "$JUDGE"
rsync -a --exclude .claude --exclude target --exclude BRIEF.md "$SANDBOX/" "$JUDGE/"

python3 - "$JUDGE/pom.xml" <<'PY'
import re, sys
p = sys.argv[1]
pom = open(p, encoding="utf-8").read()
pom = re.sub(r"\s*<plugin>(?:(?!</plugin>).)*jetty-maven-plugin.*?</plugin>", "", pom, flags=re.S)
jetty = """
            <plugin>
                <groupId>org.eclipse.jetty</groupId>
                <artifactId>jetty-maven-plugin</artifactId>
                <version>10.0.5</version>
                <configuration>
                    <webApp>
                        <contextPath>/erp-ui</contextPath>
                        <webInfIncludeJarPattern>^$</webInfIncludeJarPattern>
                        <containerIncludeJarPattern>^$</containerIncludeJarPattern>
                    </webApp>
                </configuration>
            </plugin>
        </plugins>"""
assert pom.count("</plugins>") == 1, "expected exactly one <plugins> block"
pom = pom.replace("</plugins>", jetty.lstrip("\n"), 1)
open(p, "w", encoding="utf-8").write(pom)
PY

echo "pages:"
(cd "$JUDGE/src/main/webapp" && find . -name '*.zul' -not -path './WEB-INF/*' | sed "s#^\./#  http://localhost:$PORT/erp-ui/#")
cd "$JUDGE"
exec withjdk.sh 17 mvn -o -Djetty.http.port="$PORT" jetty:run > "$JUDGE/server.log" 2>&1
