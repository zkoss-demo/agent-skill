"""Step 3: find a JDK 17+ to run the launcher with."""

import contextlib
import glob
import json
import os
import re
import shutil
import sys
from pathlib import Path

from .common import MIN_JDK, Skipped, cache_dir, debug, run, write_json_atomic


# --- Finding a JDK 17+ ---------------------------------------------------
# JAVA_HOME and `which java` are routinely an older JVM even on machines with
# several modern JDKs installed, and the launcher is Java 17 bytecode: an old
# JVM dies with UnsupportedClassVersionError *before* printing a port, which
# looks like a startup timeout. So probe candidates and verify each by running
# it, rather than trusting the environment.

def _java_candidates(explicit):
    if explicit:
        yield Path(explicit)
    env = os.environ.get("ZUL_WRITER_JAVA")
    if env:
        yield Path(env)
    if sys.platform == "darwin":
        r = run(["/usr/libexec/java_home", "-v", f"{MIN_JDK}+"], timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            yield Path(r.stdout.strip()) / "bin" / "java"
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        yield Path(java_home) / "bin" / "java"
    patterns = [
        "/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java",
        "~/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java",
        "/usr/lib/jvm/*/bin/java",
        "~/.sdkman/candidates/java/*/bin/java",
        "~/.gradle/jdks/*/bin/java",           # Gradle toolchain auto-downloads
        "C:/Program Files/*/*/bin/java.exe",
    ]
    for pattern in patterns:
        # glob.glob, not Path.glob: it takes absolute patterns (including a Windows
        # drive letter) and simply returns [] when nothing matches.
        for match in sorted(glob.glob(os.path.expanduser(pattern)), reverse=True):
            yield Path(match)
    found = shutil.which("java")
    if found:
        yield Path(found)


def _java_major(exe: Path):
    """(major, banner) for a java executable. `java -version` writes to STDERR."""
    r = run([str(exe), "-version"], timeout=10)
    text = (r.stderr or "") + (r.stdout or "")
    m = re.search(r'version "(\d+)(?:\.(\d+))?', text)
    if not m:
        return None, text.splitlines()[0] if text.strip() else ""
    major = int(m.group(1))
    if major == 1:                       # 1.8.0_x -> 8
        major = int(m.group(2) or 0)
    return major, text.splitlines()[0]


def find_java(explicit):
    cache = cache_dir() / "java.json"
    if not explicit and cache.is_file():
        with contextlib.suppress(Exception):
            entry = json.loads(cache.read_text(encoding="utf-8"))
            exe = Path(entry["exe"])
            if exe.is_file() and entry.get("mtime") == exe.stat().st_mtime:
                debug("java", f"{exe} (cached, Java {entry.get('major')})")
                return exe

    seen, rejected = set(), []
    for candidate in _java_candidates(explicit):
        if not candidate.is_file() or str(candidate) in seen:
            continue
        seen.add(str(candidate))
        major, banner = _java_major(candidate)
        if major is None:
            continue
        debug("java candidate", f"{candidate} -> {banner or f'Java {major}'}")
        if major >= MIN_JDK:
            if not explicit:
                # A one-off --java must not silently become the default for later runs.
                with contextlib.suppress(OSError):
                    write_json_atomic(cache, {"exe": str(candidate), "major": major,
                                              "mtime": candidate.stat().st_mtime})
            debug("java", f"{candidate} (Java {major})")
            return candidate
        rejected.append(f"    Java {major} at {candidate}")
        if explicit:
            break

    detail = "\n".join(rejected[:5]) if rejected else "    (none found)"
    raise Skipped(
        f"no JDK {MIN_JDK}+ found — the ZK renderer needs one (JAVA_HOME pointing at an older JDK is the usual cause).\n  Java installations checked:\n{detail}",
        "install a JDK 17+ (macOS: brew install --cask temurin@21; "
        "Linux: apt install openjdk-21-jdk), or pass --java /path/to/jdk-17/bin/java",
    )
