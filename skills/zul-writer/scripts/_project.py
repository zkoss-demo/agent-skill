"""Locating the project a .zul belongs to, shared by validate-zul.py, preview-zul.py and
extract-utility-classes.py."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

BUILD_FILES = ("pom.xml", "build.gradle", "build.gradle.kts")


def ancestors(start: Path):
    """`start`, then each parent directory up to the filesystem root."""
    current = start
    while True:
        yield current
        if current.parent == current:      # Path("/").parent == Path("/"): would spin forever
            return
        current = current.parent


def nearest_build_file(start: Path) -> Path | None:
    """The build file in `start` or its closest ancestor directory, or None."""
    for directory in ancestors(start):
        for name in BUILD_FILES:
            if (directory / name).is_file():
                return directory / name
    return None


# --- Dependencies declared in the build file itself (no build run) ---------------------

GRADLE_COORDINATE = re.compile(r"""["']([\w.\-]+):([\w.\-]+):([^"'\s]+)["']""")


def _pom_dependencies(pom: Path) -> list[tuple[str, str, str | None]]:
    text = re.sub(r'<!--.*?-->', '', pom.read_text(encoding='utf-8', errors='replace'), flags=re.S)
    text = re.sub(r'\sxmlns="[^"]*"', '', text, count=1)
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    props = {child.tag: (child.text or "").strip() for child in root.findall("properties/*")}
    found = []
    for dep in root.iter("dependency"):
        version = (dep.findtext("version") or "").strip()
        ref = re.fullmatch(r'\$\{([^}]+)\}', version)
        if ref:
            version = props.get(ref.group(1), "")
        found.append(((dep.findtext("groupId") or "").strip(),
                      (dep.findtext("artifactId") or "").strip(),
                      version if re.match(r'^\d', version) else None))
    return found


def _gradle_dependencies(build: Path) -> list[tuple[str, str, str | None]]:
    text = build.read_text(encoding='utf-8', errors='replace')
    sources = [text]
    props = build.parent / "gradle.properties"
    if props.is_file():
        sources.append(props.read_text(encoding='utf-8', errors='replace'))
    found = []
    for group, artifact, version in GRADLE_COORDINATE.findall(text):
        ref = re.fullmatch(r'\$\{?(\w+)\}?', version)
        if ref:
            version = None
            for source in sources:
                hit = re.search(rf'\b{ref.group(1)}\s*=\s*["\']?([\w.\-]+)', source)
                if hit:
                    version = hit.group(1)
                    break
        found.append((group, artifact, version if version and re.match(r'^\d', version) else None))
    return found


def build_dependencies(build: Path) -> list[tuple[str, str, str | None]]:
    """(groupId, artifactId, version) for each dependency the build file itself declares.
    A version is resolved through one ${property} (pom <properties>, the Gradle script or
    gradle.properties) and is None when it cannot be read there -- a parent pom or a BOM
    is not followed."""
    return _pom_dependencies(build) if build.name == "pom.xml" else _gradle_dependencies(build)


def zk_edition(deps: list[tuple[str, str, str | None]]) -> tuple[str, str | None] | None:
    """(edition, the artifact that decides it) from the org.zkoss.zk dependencies: zkmax is
    "ee", zkex "pe", anything else "ce" (no deciding artifact). None when the build file
    declares no org.zkoss.zk dependency, so the edition is unknown."""
    artifacts = {artifact for group, artifact, _ in deps if group == "org.zkoss.zk"}
    for artifact, edition in (("zkmax", "ee"), ("zkex", "pe")):
        if artifact in artifacts:
            return edition, artifact
    return ("ce", None) if artifacts else None


# --- A controller class's source and compiled output ------------------------------------

SKIP_DIRS = {"node_modules"}
# Hidden directories are skipped too: .git and IDE folders, and .claude/.agents/..., where a
# skill installed into the project keeps its own template pages and classes.
CLASS_OUTPUT_DIRS = ("target/classes", "build/classes/java/main", "build/classes/kotlin/main",
                     "out/production/classes", "bin")


def controller_files(project: Path, class_name: str) -> tuple[Path | None, Path | None]:
    """(source .java/.kt, compiled .class) for a fully qualified class name under `project`,
    either None when not found. A nested class (a.B$C) is looked up by its outer file."""
    relative = class_name.split('$')[0].replace('.', '/')
    source = None
    for suffix in (".java", ".kt"):
        for candidate in sorted(project.rglob(Path(relative).name + suffix)):
            parts = candidate.relative_to(project).parts
            hidden = any(part.startswith(".") for part in parts)
            if not set(parts) & SKIP_DIRS and not hidden and candidate.as_posix().endswith(relative + suffix):
                source = candidate
                break
        if source:
            break
    compiled = next((project / out / (class_name.replace('.', '/') + ".class")
                     for out in CLASS_OUTPUT_DIRS
                     if (project / out / (class_name.replace('.', '/') + ".class")).is_file()), None)
    return source, compiled


def is_stale(source: Path | None, compiled: Path | None) -> bool:
    """True when the source was edited after the class was compiled."""
    return bool(source and compiled and source.stat().st_mtime > compiled.stat().st_mtime)


VIEW_MODEL_CLASS = re.compile(r'''viewModel\s*=\s*"[^"]*@init\(\s*['"]([\w.$]+)['"]''')
APPLY_VALUE = re.compile(r'''(?<![\w-])apply\s*=\s*(["'])(.*?)\1''', re.S)
BIND_COMPOSER = "org.zkoss.bind.BindComposer"


def page_controllers(zul: Path) -> list[str]:
    """Class names the page's viewModel="@init('...')" and apply="..." attributes name, in
    order, without the MVVM binder itself and without EL-computed names."""
    text = re.sub(r'<!--.*?-->', '', zul.read_text(encoding="utf-8", errors="replace"), flags=re.S)
    names = VIEW_MODEL_CLASS.findall(text)
    for _, value in APPLY_VALUE.findall(text):
        names += [n.strip() for n in value.split(",")
                  if n.strip() and n.strip() != BIND_COMPOSER and "${" not in n]
    return list(dict.fromkeys(names))
