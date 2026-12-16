#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Marble Utility Class Extractor

Answers one question before a ZK 11+ page is written: which `z-*` utility classes
does the ZK version this project uses actually ship? Marble (the default theme since
ZK 11) lists every authorable utility class in `zul.jar` at
`web/zul/css/utility-classes.json`. The list changes between ZK versions, so the
skill never bundles one: this script copies it out of the right jar at run time.

The zul jar is looked up in this order, stopping at the first hit:

  1. --jar PATH
  2. the project's own classpath (Maven or Gradle, resolved and cached exactly as
     preview-zul.py does it), when --project or the current directory has a build file
  3. ~/.m2/repository/org/zkoss/zk/zul/<V>/zul-<V>.jar, for --zk-version V
  4. a download from the ZK Maven repositories (CE, then Eval). A version that is not
     public there, such as the EE-only 11.0.0-Beta, falls back to its -Eval build,
     which ships the same list.

Output is one `KEY: value` line per fact:

    SOURCE: project classpath (maven)
    JAR: /Users/me/.m2/repository/org/zkoss/zk/zul/11.0.0-Beta/zul-11.0.0-Beta.jar
    ZUL_VERSION: 11.0.0-Beta
    MANIFEST: <skill>/assets/utility-classes/11.0.0-Beta.json (written)
    CLASSES: 492 (schemaVersion 1)

A ZK version without Marble (10 and earlier) prints `MANIFEST: none` and exits 0:
that is an answer, not a failure.

No usage ping: like detect-pattern.py, this runs inside a skill invocation that
already reports itself through validate-zul.py and preview-zul.py.

Usage:
    uv run extract-utility-classes.py [--project DIR] [--zk-version V] [--jar PATH]
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
import types
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
# `_project` and the `preview` package live beside this script. sys.path[0] is normally that
# directory, but PYTHONSAFEPATH=1 (and python -P) removes it, so the entry is added explicitly.
sys.path.insert(0, str(SCRIPTS_DIR))
from _project import nearest_build_file  # noqa: E402
from preview.common import ZK_CE_REPO, ZK_EVAL_REPO  # noqa: E402

MANIFEST_DIR = SCRIPTS_DIR.parent / "assets" / "utility-classes"
MANIFEST_ENTRY = "web/zul/css/utility-classes.json"
KNOWN_SCHEMA_VERSION = 1
M2_ZUL_DIR = Path.home() / ".m2" / "repository" / "org" / "zkoss" / "zk" / "zul"
REPOS = (ZK_CE_REPO, ZK_EVAL_REPO)
DOWNLOAD_TIMEOUT = 120
ZUL_JAR = re.compile(r"^zul-(\d.*)\.jar$")


def load_preview_modules():
    """preview-zul.py owns Maven/Gradle classpath resolution and its cache. Reusing
    it keeps one resolver, so this script finds the same jar a render would use.
    The code lives in the `preview` package beside it."""
    from preview import classpath, common
    return classpath, common


def jar_from_project(project: Path, zk_version: str | None):
    """(jar, kind) from the project's resolved classpath, or (None, reason)."""
    classpath, common = load_preview_modules()
    if nearest_build_file(project) is None:
        return None, "no pom.xml or build.gradle"
    args = types.SimpleNamespace(classpath=None, project=str(project), refresh=False,
                                 zk_version=zk_version or common.DEFAULT_ZK_VERSION)
    try:
        # The .zul path only scopes a Gradle multi-project lookup; any name under
        # the project directory selects the project itself.
        resolved = classpath.resolve_classpath(project / "page.zul", args, [])
    except common.Skipped as skipped:
        return None, str(skipped)
    if resolved["kind"].startswith("probe"):
        # The project did not resolve and preview fell back to stock ZK. That jar
        # says nothing about this project, so let the later steps decide.
        return None, "project classpath did not resolve"
    for jar in resolved["jars"]:
        if ZUL_JAR.match(jar.name):
            return jar, f"project classpath ({resolved['kind']})"
    return None, "no zul jar on the project classpath"


def jar_from_m2(version: str):
    jar = M2_ZUL_DIR / version / f"zul-{version}.jar"
    return jar if jar.is_file() else None


def download_candidates(version: str):
    yield version
    if not version.endswith("-Eval"):
        yield f"{version}-Eval"


def download_jar(version: str, into: Path):
    """(jar, version actually fetched) or (None, None)."""
    for candidate in download_candidates(version):
        for repo in REPOS:
            url = f"{repo}/org/zkoss/zk/zul/{candidate}/zul-{candidate}.jar"
            target = into / f"zul-{candidate}.jar"
            try:
                with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT) as response, \
                        open(target, "wb") as out:
                    shutil.copyfileobj(response, out)
                return target, candidate
            except (urllib.error.URLError, OSError):
                continue
    return None, None


def extract(jar: Path, zul_version: str) -> int:
    print(f"JAR: {jar}")
    print(f"ZUL_VERSION: {zul_version}")
    with zipfile.ZipFile(jar) as archive:
        if MANIFEST_ENTRY not in archive.namelist():
            print(f"MANIFEST: none -- ZK {zul_version} ships no Marble utility classes "
                  "(Marble is ZK 11+); write CSS classes instead")
            return 0
        data = archive.read(MANIFEST_ENTRY)

    manifest = json.loads(data)
    target = MANIFEST_DIR / f"{zul_version}.json"
    if target.is_file() and target.read_bytes() == data:
        state = "already present"
    else:
        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        state = "written"
    print(f"MANIFEST: {target} ({state})")
    schema = manifest.get("schemaVersion")
    print(f"CLASSES: {len(manifest.get('classes', []))} (schemaVersion {schema})")
    if schema != KNOWN_SCHEMA_VERSION:
        print(f"WARNING: schemaVersion {schema} is not the {KNOWN_SCHEMA_VERSION} this skill "
              "was written against; read the fields before relying on them")
    return 0


def zul_version_of(jar: Path, fallback: str | None) -> str:
    match = ZUL_JAR.match(jar.name)
    if match:
        return match.group(1)
    if fallback:
        return fallback
    raise SystemExit(f"error: cannot tell the ZK version from {jar.name}; pass --zk-version")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Copy Marble's utility-classes.json out of the zul jar a project uses")
    parser.add_argument("--project", type=Path, default=Path.cwd(),
                        help="project root to resolve the zul jar from (default: cwd)")
    parser.add_argument("--zk-version", dest="zk_version",
                        help="ZK version to use when the project does not resolve, e.g. 11.0.0-Beta")
    parser.add_argument("--jar", type=Path, help="a zul jar to read directly")
    args = parser.parse_args(argv)

    if args.jar:
        if not args.jar.is_file():
            print(f"error: no such jar: {args.jar}", file=sys.stderr)
            return 2
        print("SOURCE: --jar")
        return extract(args.jar, zul_version_of(args.jar, args.zk_version))

    jar, why = jar_from_project(args.project.resolve(), args.zk_version)
    if jar:
        print(f"SOURCE: {why}")
        return extract(jar, zul_version_of(jar, None))

    if not args.zk_version:
        print(f"error: could not find the project's zul jar ({why}); "
              "pass --zk-version V or --jar PATH", file=sys.stderr)
        return 2

    jar = jar_from_m2(args.zk_version)
    if jar:
        print(f"SOURCE: local Maven repository ({why})")
        return extract(jar, args.zk_version)

    with tempfile.TemporaryDirectory() as tmp:
        jar, fetched = download_jar(args.zk_version, Path(tmp))
        if jar is None:
            print(f"error: zul {args.zk_version} is not in ~/.m2 and could not be downloaded "
                  f"from {' or '.join(REPOS)}", file=sys.stderr)
            return 1
        note = "" if fetched == args.zk_version else \
            f"; {args.zk_version} is not public, used {fetched}, which ships the same list"
        print(f"SOURCE: download{note}")
        # Saved under the version asked for, so the validator finds it by that name.
        return extract(jar, args.zk_version)


if __name__ == "__main__":
    sys.exit(main())
