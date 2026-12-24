"""--replace: render the page as it would be with one or two project files swapped for edited
copies, without writing anything into the project.

A docroot file (the page, an included page, a stylesheet, an image) is swapped in a temporary
copy of the whole docroot, so includes, relative paths and WEB-INF/zk.xml keep working; the
launcher then serves that copy. A copy outside the docroot cannot be served on its own: its
includes would not resolve. A .java file is compiled against the project's classpath into a
temporary directory that goes first on the launcher's classpath, so its class shadows the
project's own. Everything temporary is deleted when the process exits."""

import argparse
import atexit
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import NamedTuple, Optional

from .common import debug

# Past this size the copy is named on the REPLACED: line with what it cost, so a slow run
# explains itself (a docroot that holds node_modules or media files).
LARGE_DOCROOT_BYTES = 200 * 1024 * 1024
JAVAC_TIMEOUT = 120
_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)


class Replacement(NamedTuple):
    original: Path       # the project's file
    copy: Path           # the edited copy that stands in for it


class Variant(NamedTuple):
    """What a --replace run changed, for the REPLACED: line and the JSON report."""
    docroot: Path                 # the project's docroot, which is not touched
    entries: list                 # (original as shown, copy, how) per replacement
    copied: Optional[str]         # the docroot copy's cost, only when it was large


def replace_spec(spec: str) -> Replacement:
    """`<project file>=<edited copy>`, split at the first '=', both of which must exist."""
    original, sep, copy = spec.partition("=")
    if not sep or not original.strip() or not copy.strip():
        raise argparse.ArgumentTypeError(f"expected <project file>=<edited copy>, got {spec!r}")
    pair = Replacement(Path(original.strip()).expanduser(), Path(copy.strip()).expanduser())
    for role, path in (("project file", pair.original), ("edited copy", pair.copy)):
        if not path.is_file():
            raise argparse.ArgumentTypeError(f"{role} {path} is not a file")
    return Replacement(pair.original.resolve(), pair.copy.resolve())


def split(replacements, docroot: Path):
    """(docroot files, .java files). Raises ValueError for a file that is neither, which this
    tool cannot swap: a resource such as a .properties file is read through the classpath."""
    web, java = [], []
    for pair in replacements:
        if pair.original == pair.copy:
            raise ValueError(f"--replace {pair.original}: the edited copy is the project file itself")
        if pair.original.suffix == ".java":
            if pair.copy.suffix != ".java":
                raise ValueError(f"--replace {pair.original}: the edited copy must be a .java file")
            java.append(pair)
        elif pair.original.is_relative_to(docroot):
            web.append(pair)
        else:
            raise ValueError(f"--replace {pair.original}: only a file inside the docroot "
                             f"({docroot}) or a .java source can be replaced")
    return web, java


def _scratch() -> Path:
    path = Path(tempfile.mkdtemp(prefix="zul-writer-variant-"))
    atexit.register(shutil.rmtree, path, ignore_errors=True)
    return path


def copy_docroot(docroot: Path, web) -> tuple[Path, Optional[str]]:
    """A temporary copy of the docroot with each edited copy in its original's place, and the
    copy's cost when it was large enough to explain a slow run."""
    started, size = time.monotonic(), 0

    def counting_copy(src, dst):
        nonlocal size
        size += os.path.getsize(src)
        return shutil.copy2(src, dst)

    served = _scratch() / docroot.name
    shutil.copytree(docroot, served, copy_function=counting_copy, ignore_dangling_symlinks=True)
    for pair in web:
        shutil.copyfile(pair.copy, served / pair.original.relative_to(docroot))
    elapsed = time.monotonic() - started
    debug("variant docroot", f"{served} ({size / 1048576:.1f} MB copied in {elapsed:.1f}s)")
    cost = (f"docroot copy {size / 1048576:.0f} MB took {elapsed:.1f}s"
            if size > LARGE_DOCROOT_BYTES else None)
    return served, cost


def _javac(java: Path) -> Path:
    javac = java.with_name("javac.exe" if os.name == "nt" else "javac")
    if not javac.is_file():
        raise ValueError(f"--replace of a .java file needs javac, and there is none beside {java} "
                         f"(a JRE rather than a JDK?); pass --java with the java of a JDK 17+")
    return javac


def compile_java(java_pairs, java: Path, classpath) -> tuple[Path, list]:
    """The directory of classes compiled from the edited copies, and each one's display name.
    The copies are compiled under their originals' file names, since javac requires a public
    class to live in a file of its name and a copy is usually named something else."""
    work = _scratch()
    sources, names = [], []
    for pair in java_pairs:
        text = pair.copy.read_text(encoding="utf-8", errors="replace")
        package = (_PACKAGE.search(text) or [None, ""])[1]
        source = work / "src" / Path(*package.split(".")) / pair.original.name if package \
            else work / "src" / pair.original.name
        source.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pair.copy, source)
        sources.append(source)
        names.append(f"{package.replace('.', '/') + '/' if package else ''}{pair.original.name}")
    classes = work / "classes"
    # An argument file, because a project classpath can pass the Windows command-line limit.
    argfile = work / "javac.args"
    lines = ["-d", str(classes), "-g", "-parameters", "-encoding", "UTF-8", "-nowarn",
             "-cp", os.pathsep.join(str(p) for p in classpath), *map(str, sources)]
    # Every argument quoted, with \ and " escaped, which is how javac reads a quoted one.
    argfile.write_text("\n".join('"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"'
                                 for a in lines), encoding="utf-8")
    command = [str(_javac(java)), f"@{argfile}"]
    debug("javac", " ".join(command))
    done = subprocess.run(command, capture_output=True, text=True, timeout=JAVAC_TIMEOUT)
    if done.returncode != 0:
        output = (done.stderr or done.stdout).strip()
        # javac names the renamed file it compiled; the caller knows the copy they wrote.
        for source, pair in zip(sources, java_pairs):
            output = output.replace(str(source), str(pair.copy))
        output = output.splitlines()
        shown = "\n".join(f"    {line}" for line in output[:30])
        more = f"\n    (+{len(output) - 30} more lines)" if len(output) > 30 else ""
        raise ValueError(f"--replace: javac could not compile the edited copy "
                         f"(exit {done.returncode}):\n{shown}{more}")
    return classes, names


def replaced_value(variant: Variant) -> str:
    """The REPLACED: line: what stood in for what, and how to read the run."""
    parts = [f"{shown} ← {copy}{f' ({how})' if how else ''}" for shown, copy, how in variant.entries]
    note = (f" — a variant render: the project is unchanged (docroot {variant.docroot}), "
            f"and line numbers below are the copies'")
    return "; ".join(parts) + note + (f"; {variant.copied}" if variant.copied else "")
