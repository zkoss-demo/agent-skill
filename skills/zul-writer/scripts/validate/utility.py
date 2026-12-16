"""Layer 8: Marble utility classes."""

import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from .common import ASSETS_DIR, parse_major_version


# --- Layer 8: Marble utility classes ---------------------------------------

UTILITY_MANIFEST_DIR = ASSETS_DIR / "utility-classes"
DYNAMIC_CLASS_VALUE = re.compile(r'\$\{|@\s*\w+\s*\(')


def find_utility_manifest(zk_version: str) -> Path | None:
    """The utility-classes.json extract-utility-classes.py wrote for this version.

    An exact match wins. A bare major version ("11") or a version that was never
    extracted falls back to the newest manifest of the same major line, because the
    class list moves little within one; the layer prints which file it read.
    """
    exact = UTILITY_MANIFEST_DIR / f"{zk_version.strip()}.json"
    if exact.is_file():
        return exact
    major = parse_major_version(zk_version)
    same_line = [m for m in UTILITY_MANIFEST_DIR.glob("*.json")
                 if parse_major_version(m.stem) == major]
    return max(same_line, key=lambda m: m.stat().st_mtime) if same_line else None


VSTACK_CLASS = re.compile(r'^z-vstack(?:-\w+)?$')
HIDING_CLASSES = {"z-d-none", "z-invisible"}


def find_vstack_hidden_siblings(file_path: Path) -> list[str]:
    """
    Layer 8 (advisory): a z-vstack-* container with a child that can be hidden.

    z-vstack-* spaces children with `.z-vstack-* > * + * { margin-top }`, and that
    selector reads DOM order, not visibility: a hidden child still counts as the
    sibling before, so the next child keeps its gap with nothing visible above it.
    Measured on 11.0.0-Beta-Eval under z-vstack-md: 16px after visible="false" or
    z-d-none, 36px after z-invisible. A flex gap skips hidden children. The last child
    is not reported -- nothing follows it to inherit the gap.
    """
    notes = []
    try:
        try:
            from lxml import etree
            root = etree.parse(str(file_path)).getroot()
        except ImportError:
            root = ET.parse(file_path).getroot()
    except Exception:
        return []
    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        tokens = (elem.get("sclass") or elem.get("class") or "").split()
        stack = next((t for t in tokens if VSTACK_CLASS.match(t)), None)
        if stack is None:
            continue
        children = [c for c in elem if isinstance(c.tag, str)]
        for child in children[:-1]:
            child_tokens = set((child.get("sclass") or child.get("class") or "").split())
            if "visible" in {k.split('}')[-1] for k in child.attrib} or child_tokens & HIDING_CLASSES:
                line = getattr(child, "sourceline", None)
                where = f"Line {line}: " if line else ""
                tag = child.tag.split('}')[-1]
                notes.append(f'{where}<{tag}> can be hidden inside a {stack} container: the child '
                             f'after it keeps its margin-top gap with nothing visible above it. Use '
                             f'"z-d-flex z-flex-col z-gap-*" on the container instead -- a flex gap '
                             f'skips hidden children.')
    return notes


def extract_utility_manifest(zul_path: Path, zk_version: str) -> tuple[Path | None, str]:
    """Run extract-utility-classes.py for the project around zul_path, so Layer 8 does
    not depend on an agent remembering to run it first. Returns (manifest, reason)."""
    extractor = Path(__file__).resolve().parent.parent / "extract-utility-classes.py"
    cmd = [sys.executable, str(extractor), "--project", str(zul_path.resolve().parent)]
    if re.match(r'^\d+\.\d+', zk_version.strip()):
        cmd += ["--zk-version", zk_version.strip()]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"extract-utility-classes.py did not finish: {exc}"
    match = re.search(r'^MANIFEST: (\S+)', result.stdout, flags=re.M)
    if match and match.group(1) != "none":
        return Path(match.group(1)), "extracted now"
    if match:
        return None, f"ZK {zk_version} ships no Marble utility classes"
    if "--zk-version" not in cmd:
        return None, (f"no project build file to read the zul jar from, and --zk-version "
                      f"{zk_version} is too coarse to fetch one; pass the full version, "
                      f"e.g. --zk-version 11.0.0")
    reason = (result.stderr.strip().splitlines() or ["no MANIFEST line"])[-1]
    return None, reason.removeprefix("error: ")


def find_unknown_utility_classes(file_path: Path, manifest: Path,
                                 element_names: set[str]) -> list[str]:
    """
    Layer 8 (advisory): z-* tokens in sclass/class that the manifest does not list.

    A misspelt utility class fails silently -- the browser ignores a class nothing
    defines, so the page renders, just without the spacing or layout the author meant.
    Two families also start with z- and are not utilities, so they are never reported:
    icon classes (z-icon-*) and a component's own zclass and its parts
    (z-button, z-grid-body, ...), recognised by a schema element name after z-.
    Reports and never fails: the manifest is a snapshot, and a theme of the
    project's own may add z- classes of its own.
    """
    known = {entry["name"] for entry in
             json.loads(manifest.read_text(encoding="utf-8")).get("classes", [])}
    notes = []
    try:
        try:
            from lxml import etree
            root = etree.parse(str(file_path)).getroot()
        except ImportError:
            root = ET.parse(file_path).getroot()
        for elem in root.iter():
            if not isinstance(elem.tag, str):
                continue
            tag = elem.tag.split('}')[-1]
            for attr_name, value in elem.attrib.items():
                local = attr_name.split('}')[-1]
                if local not in ("sclass", "class") or DYNAMIC_CLASS_VALUE.search(value or ""):
                    continue
                for token in (value or "").split():
                    if not token.startswith("z-") or token in known or token.startswith("z-icon-"):
                        continue
                    if any(token == f"z-{name}" or token.startswith(f"z-{name}-")
                           for name in element_names):
                        continue
                    line = getattr(elem, "sourceline", None)
                    where = f"Line {line}: " if line else ""
                    notes.append(f'{where}<{tag} {local}="...{token}...">: '
                                 f'{token} is not a Marble utility class')
    except Exception:
        return []
    return notes
