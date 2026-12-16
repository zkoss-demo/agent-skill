"""The target ZK version, read from the nearest pom.xml / build.gradle."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path


# --- Target version from the project's build file ---------------------------

BUILD_FILE_NAMES = ("pom.xml", "build.gradle", "build.gradle.kts")
GRADLE_ZK_DEP = re.compile(r"""["']org\.zkoss\.zk:[\w-]+:([^"'\s]+)["']""")


def _pom_zk_version(pom: Path) -> str | None:
    text = re.sub(r'<!--.*?-->', '', pom.read_text(encoding='utf-8', errors='replace'), flags=re.S)
    text = re.sub(r'\sxmlns="[^"]*"', '', text, count=1)
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    props = {child.tag: (child.text or "").strip() for child in root.findall("properties/*")}
    for dep in root.iter("dependency"):
        if (dep.findtext("groupId") or "").strip() != "org.zkoss.zk":
            continue
        version = (dep.findtext("version") or "").strip()
        ref = re.fullmatch(r'\$\{([^}]+)\}', version)
        if ref:
            version = props.get(ref.group(1), "")
        if re.match(r'^\d', version):
            return version
    return None


def _gradle_zk_version(build: Path) -> str | None:
    text = build.read_text(encoding='utf-8', errors='replace')
    match = GRADLE_ZK_DEP.search(text)
    if not match:
        return None
    version = match.group(1)
    ref = re.fullmatch(r'\$\{?(\w+)\}?', version)
    if ref:
        sources = [text]
        props = build.parent / "gradle.properties"
        if props.is_file():
            sources.append(props.read_text(encoding='utf-8', errors='replace'))
        for source in sources:
            found = re.search(rf'\b{ref.group(1)}\s*=\s*["\']?([\w.\-]+)', source)
            if found:
                return found.group(1)
        return None
    return version if re.match(r'^\d', version) else None


def detect_zk_version(start: Path) -> tuple[str | None, Path | None]:
    """The ZK version the nearest build file above `start` depends on, read from the file
    itself (no build run): a pom's org.zkoss.zk dependency, resolving one ${property}
    from <properties>, or a Gradle "org.zkoss.zk:<artifact>:<version>" coordinate,
    resolving one $property from the script or gradle.properties. A version inherited
    from a parent pom or a BOM is not followed -- the caller says what it fell back to."""
    directory = start.resolve()
    if directory.is_file():
        directory = directory.parent
    for candidate in (directory, *directory.parents):
        for name in BUILD_FILE_NAMES:
            build = candidate / name
            if build.is_file():
                version = (_pom_zk_version(build) if name == "pom.xml"
                           else _gradle_zk_version(build))
                return version, build
    return None, None


def resolve_zk_version(explicit: str | None, start: Path) -> str:
    """--zk-version when given; otherwise the project's own version, announced either way
    so a reader can see which schema the run used and why."""
    if explicit:
        return explicit
    version, build = detect_zk_version(start)
    if version:
        print(f"ZK version: {version} (from {build})")
        return version
    where = (f"no ZK dependency version readable in {build}" if build
             else "no pom.xml or build.gradle above it")
    print(f"ZK version: 10 (default -- {where}; pass --zk-version to set it)")
    return "10"
