#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
ZK Project Inspector

Answers Step 1's lookups in one run, so they are read rather than remembered: the ZK
version, edition, ZK Charts dependency, theme and density, webapp root and the MVC/MVVM
convention of a project. Given a .zul, it also names the controllers the page applies
and where their source and compiled class are -- and whether that class is older than
its source, which makes a --run-controllers render show the previous code.

Everything is read from the files themselves; no build tool runs. A version inherited
from a parent pom or a BOM is not followed, and the line says when it fell back.

Output is one `KEY: value` line per fact:

    PROJECT: /work/shop (pom.xml)
    ZK_VERSION: 10.3.0 (from pom.xml)
    ZK_EDITION: ee (zkmax)
    ZKCHARTS: none -- ask before adding org.zkoss.chart:zkcharts
    THEME: default
    DENSITY: not set
    WEBAPP: src/main/webapp
    SCANNED: 23 .zul files under /work/shop
    PATTERN: mvvm (MVC 0, MVVM 23)
    USE: mvvm -- every page here that names a controller is MVVM
    PAGE: src/main/webapp/orders.zul
    PAGE_PATTERN: mvvm
    CONTROLLER: com.shop.OrdersVM
      SOURCE: src/main/java/com/shop/OrdersVM.java
      CLASS: target/classes/com/shop/OrdersVM.class (STALE -- ...)

No usage ping: like detect-pattern.py, this runs inside a skill invocation that already
reports itself through validate-zul.py.

Usage:
    uv run inspect-project.py [<project-dir> | <page.zul>] [--latest-zkcharts]
"""

import argparse
import importlib.util
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
from _project import (build_dependencies, controller_files, is_stale,  # noqa: E402
                      nearest_build_file, page_controllers)
from preview.common import ZK_EVAL_REPO  # noqa: E402

ZKCHARTS_METADATA = f"{ZK_EVAL_REPO}/org/zkoss/chart/zkcharts/maven-metadata.xml"
VALIDATOR_DEFAULT_VERSION = "10"
SKIP_DIRS = {"target", "build", "out", "node_modules"}
# Hidden directories are skipped too: .git and IDE folders, and .claude/.agents/..., where a
# skill installed into the project keeps its own template pages and classes.
LIBRARY_PROPERTY = re.compile(
    r'<library-property>\s*<name>\s*([\w.]+)\s*</name>\s*<value>\s*([^<]*?)\s*</value>', re.S)


def load_detect_pattern():
    """detect-pattern.py has a hyphen in its name, so it is loaded by path."""
    spec = importlib.util.spec_from_file_location("detect_pattern", SCRIPTS_DIR / "detect-pattern.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def release_from_metadata(xml_text: str) -> str | None:
    try:
        return (ET.fromstring(xml_text).findtext("versioning/release") or "").strip() or None
    except ET.ParseError:
        return None


def latest_zkcharts() -> str:
    try:
        with urllib.request.urlopen(ZKCHARTS_METADATA, timeout=30) as response:
            release = release_from_metadata(response.read().decode("utf-8", "replace"))
    except OSError as failure:
        return f"unknown ({failure})"
    return f"{release} (from {ZKCHARTS_METADATA})" if release else "unknown (no <release> in metadata)"


def find_webapp(root: Path) -> Path | None:
    conventional = root / "src" / "main" / "webapp"
    if conventional.is_dir():
        return conventional
    for web_inf in sorted(root.rglob("WEB-INF")):
        dirs = web_inf.relative_to(root).parts
        if web_inf.is_dir() and not SKIP_DIRS & set(dirs) and not any(d.startswith(".") for d in dirs):
            return web_inf.parent
    return None


def edition(deps) -> str:
    artifacts = {artifact for group, artifact, _ in deps if group == "org.zkoss.zk"}
    if "zkmax" in artifacts:
        return "ee (zkmax)"
    if "zkex" in artifacts:
        return "pe (zkex)"
    return "ce" if artifacts else "unknown (no org.zkoss.zk dependency in the build file)"


def rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def report_project(root: Path, build: Path | None, latest: bool) -> None:
    deps = build_dependencies(build) if build else []
    if build:
        print(f"PROJECT: {root} ({build.name})")
    else:
        print(f"PROJECT: none (no pom.xml or build.gradle above {root})")

    zk = next((v for g, _, v in deps if g == "org.zkoss.zk" and v), None)
    if zk:
        print(f"ZK_VERSION: {zk} (from {build.name})")
    else:
        why = f"no ZK version readable in {build.name}" if build else "no build file"
        print(f"ZK_VERSION: {VALIDATOR_DEFAULT_VERSION} (default -- {why}; validate-zul.py "
              f"falls back to the same)")
    print(f"ZK_EDITION: {edition(deps)}")

    charts = next(((v or "version not readable") for g, a, v in deps
                   if g == "org.zkoss.chart" and a == "zkcharts"), None)
    print(f"ZKCHARTS: {charts} (from {build.name})" if charts
          else "ZKCHARTS: none -- ask before adding org.zkoss.chart:zkcharts")
    if latest:
        print(f"ZKCHARTS_LATEST: {latest_zkcharts()}")

    webapp = find_webapp(root)
    zk_xml = webapp / "WEB-INF" / "zk.xml" if webapp else None
    props = {}
    if zk_xml and zk_xml.is_file():
        text = re.sub(r'<!--.*?-->', '', zk_xml.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        props = dict(LIBRARY_PROPERTY.findall(text))
    preferred = props.get("org.zkoss.theme.preferred")
    print(f"THEME: {preferred} (from {rel(zk_xml, root)} org.zkoss.theme.preferred)" if preferred
          else "THEME: default")
    theme_jars = [f"{a} {v or ''}".strip() for g, a, v in deps if g == "org.zkoss.theme"]
    if theme_jars:
        print(f"THEME_JARS: {', '.join(theme_jars)}")
    density = props.get("org.zkoss.theme.marble.density")
    print(f"DENSITY: {density} (from {rel(zk_xml, root)})" if density else "DENSITY: not set")
    print(f"WEBAPP: {rel(webapp, root)}" if webapp else "WEBAPP: none")


def report_page(zul: Path, root: Path, detect) -> None:
    mvc, mvvm = detect.signals(zul)
    pattern = "both" if mvc and mvvm else "mvc" if mvc else "mvvm" if mvvm else "none"
    print(f"PAGE: {rel(zul, root)}")
    print(f"PAGE_PATTERN: {pattern}")
    for name in page_controllers(zul):
        source, compiled = controller_files(root, name)
        print(f"CONTROLLER: {name}")
        print(f"  SOURCE: {rel(source, root)}" if source else "  SOURCE: not found")
        if compiled is None:
            print("  CLASS: not compiled")
        elif is_stale(source, compiled):
            print(f"  CLASS: {rel(compiled, root)} (STALE -- the source was edited after it was "
                  f"compiled; build before --run-controllers)")
        else:
            print(f"  CLASS: {rel(compiled, root)} (up to date)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Print the project facts Step 1 needs, and a page's controllers.")
    parser.add_argument("target", nargs="?", default=".",
                        help="project directory or a .zul inside it (default: current directory)")
    parser.add_argument("--latest-zkcharts", action="store_true",
                        help="also look up the newest ZK Charts release (needs network)")
    args = parser.parse_args(argv)

    target = Path(args.target).resolve()
    if not target.exists():
        print(f"ERROR: not found: {target}", file=sys.stderr)
        return 2
    start = target.parent if target.is_file() else target
    build = nearest_build_file(start)
    root = build.parent if build else start

    detect = load_detect_pattern()
    report_project(root, build, args.latest_zkcharts)
    detect.main([str(root), "--list", "3"])
    if target.is_file():
        report_page(target, root, detect)
    return 0


if __name__ == "__main__":
    sys.exit(main())
