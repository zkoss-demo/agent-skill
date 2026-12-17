"""Step 4: get zk-preview-launcher.jar (cached, pointed at, or downloaded and verified)."""

import collections
import hashlib
import os
import urllib.error
import urllib.parse
import urllib.request
from _skill_meta import SKILL_VERSION
from pathlib import Path

from .common import LAUNCHER_SHA256, LAUNCHER_URL, LAUNCHER_VERSION, Skipped, cache_dir, debug


# --- The launcher jar ----------------------------------------------------
# Four sources, first hit wins, and the winner is reported on the LAUNCHER: line.
# Naming it is not cosmetic: "the render looks wrong" and "the render used a jar I
# forgot I had pointed at" are indistinguishable otherwise, and the two hand-pointed
# sources are exactly the ones a caller forgets.

# `named_not_pinned`: the caller pointed at a jar whose bytes are not the pinned release. That is
# a choice rather than a fault -- the usual reason is a jar just built -- so it is stated once on
# the LAUNCHER: line (see launcher_line) and not raised as a warning.
LauncherJar = collections.namedtuple("LauncherJar", "path version source named_not_pinned",
                                     defaults=(False,))


def launcher_line(launcher: LauncherJar) -> str:
    """The LAUNCHER: value. A jar named by hand whose digest is not the pin is a build this
    script cannot name, so it is identified by path and digest instead of by a version."""
    if launcher.named_not_pinned:
        return (f"{launcher.path} (named by {launcher.source}, not the pinned {LAUNCHER_VERSION} "
                f"build; {launcher.version})")
    return f"{launcher.version} ({launcher.source})"


def launcher_url(version: str) -> str:
    """The release-asset URL for an arbitrary version. Derived from LAUNCHER_URL by
    substitution rather than re-templated, so repointing LAUNCHER_URL (a mirror, a
    test server) covers every version and not just the pinned one."""
    return LAUNCHER_URL.replace(LAUNCHER_VERSION, version)


def resolve_launcher(explicit, version, warnings) -> LauncherJar:
    """Step 4. --launcher-jar > $ZUL_WRITER_LAUNCHER_JAR > cache > pinned download."""
    if explicit:
        return _pointed_at_launcher(Path(explicit).expanduser(), version,
                                    "--launcher-jar")
    env = os.environ.get("ZUL_WRITER_LAUNCHER_JAR")
    if env:
        return _pointed_at_launcher(Path(env).expanduser(), version,
                                    "env ZUL_WRITER_LAUNCHER_JAR")
    return _cached_or_downloaded_launcher(version, warnings)


def _pointed_at_launcher(jar: Path, version, source) -> LauncherJar:
    """Levels 1-2: a jar the caller named by hand. The digest is still checked, but a
    mismatch is only reported (on the LAUNCHER: line) — the usual reason to name one is a
    jar you just built, whose bytes cannot match the pin by definition. Failing closed
    here would make a local launcher build unusable, which is the entire point of the
    override."""
    debug("launcher jar", f"{jar} ({source})")
    if not jar.is_file():
        raise Skipped(f"launcher jar not found at {jar}",
                      "correct --launcher-jar / ZUL_WRITER_LAUNCHER_JAR, or unset it "
                      "to download the pinned release")
    # Only the pinned version has an expected digest; for any other --launcher-version
    # there is nothing here to compare against.
    if version == LAUNCHER_VERSION:
        actual = _sha256(jar)
        if actual != LAUNCHER_SHA256:
            # Do not call it that version on the LAUNCHER: line. The digest is
            # the only thing that identifies a launcher build -- the jar's manifest carries
            # no version and the cache stores it under a plain name -- so bytes that are not
            # the pinned ones are a build this script cannot name. It used to print the
            # requested version regardless, which meant a run against a locally built 1.0.3
            # announced itself as 1.0.2.
            #
            # Worth more than tidiness now: WARNINGS reads a missing docroot asset as a real
            # defect, and that reading is only true from launcher 1.0.3 onwards. Anyone
            # judging those lines has to know what actually ran, and this line is where they
            # would look.
            return LauncherJar(jar, f"unidentified build sha256:{actual[:12]}", source,
                               named_not_pinned=True)
    # A caller-supplied --launcher-version has nothing to check against, so it is reported as
    # given. That is an assertion by the caller rather than a verified fact, and it is the one
    # remaining way this line can name a version nobody proved.
    return LauncherJar(jar, version, source)


def _cached_or_downloaded_launcher(version, warnings) -> LauncherJar:
    """Levels 3-4. Nobody chose these bytes, so nothing unverified is ever executed on
    this path: a digest mismatch is fatal, not advisory."""
    target = cache_dir() / "launcher" / version / "zk-preview-launcher.jar"
    sidecar = target.with_name(f"{target.name}.sha256")
    url = launcher_url(version)
    pinned = version == LAUNCHER_VERSION

    # A --launcher-version this script does not pin has no built-in digest, so the
    # release's own .sha256 is the only reference there is. Same origin as the jar, so
    # it catches a corrupt or truncated download and not a tampered release — hence the
    # warning further down, and hence it is cached beside the jar so that a later run
    # can re-verify offline.
    expected = LAUNCHER_SHA256 if pinned else _read_sidecar_digest(sidecar)

    if target.is_file() and expected and _sha256(target) == expected:
        debug("launcher jar", f"{target} (cached, sha256 verified)")
        if not pinned:
            warnings.append(_release_digest_warning(version))
        return LauncherJar(target, version, "cache")

    if not pinned:
        expected = _fetch_release_digest(url, version)
        warnings.append(_release_digest_warning(version))
    debug("launcher jar", f"downloading {url}")

    target.parent.mkdir(parents=True, exist_ok=True)
    # pid-suffixed so two concurrent runs can't scribble on each other, and never
    # placed at the real path until the digest checks out.
    part = target.with_name(f"{target.name}.part{os.getpid()}")
    digest = hashlib.sha256()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"zul-writer-skill/{SKILL_VERSION}"})
        with urllib.request.urlopen(req, timeout=60) as response, open(part, "wb") as out:
            for chunk in iter(lambda: response.read(65536), b""):
                digest.update(chunk)
                out.write(chunk)
    except urllib.error.HTTPError as e:
        part.unlink(missing_ok=True)
        if e.code == 404:
            raise Skipped(
                f"the pinned launcher release asset does not exist (HTTP 404):\n  {url}",
                "this skill's LAUNCHER_VERSION may be stale — update the zul-writer skill, "
                "or pass --launcher-jar <path to a local jar>",
            )
        raise Skipped(f"could not download the launcher jar (HTTP {e.code})",
                      f"retry later, or download {url} manually to {target}")
    except Exception as e:
        part.unlink(missing_ok=True)
        raise Skipped(
            f"could not download the launcher jar: {e}",
            f"you appear to be offline. Download\n    {url}\n  and save it as\n    {target}\n"
            "  or re-run with --launcher-jar <path>",
        )

    actual = digest.hexdigest()
    if actual != expected:
        part.unlink(missing_ok=True)
        raise Skipped(
            f"the downloaded launcher jar does not match its pinned SHA-256\n"
            f"    expected {expected}\n    got      {actual}\n"
            "  The partial download was deleted and NOT used.",
            "re-run (transient corruption), or pass --launcher-jar <a jar you trust>",
        )
    os.replace(part, target)
    if not pinned:
        # Written only for an unpinned version: the pinned one is re-checked against
        # LAUNCHER_SHA256, which no file on disk can weaken.
        sidecar.write_text(f"{expected}  {target.name}\n", encoding="utf-8")
    debug("launcher jar", f"{target} (downloaded, sha256 {actual})")
    return LauncherJar(target, version, "downloaded")


def _release_digest_warning(version):
    return (f"launcher {version} came from --launcher-version, so it was verified against "
            f"the checksum published beside the release rather than the digest pinned in "
            f"this script — that detects a corrupt download, not a tampered release")


def _read_sidecar_digest(path: Path):
    """The digest cached beside an unpinned download, so a later run re-verifies it
    without the network. None when absent or unreadable — the caller then re-downloads
    rather than trusting an unverifiable file."""
    try:
        fields = path.read_text(encoding="utf-8").split()
    except OSError:
        return None
    return _valid_sha256(fields[0]) if fields else None


def _fetch_release_digest(url, version) -> str:
    """The `.sha256` GitHub publishes beside the asset. Fail closed when it is missing:
    a version whose expected digest cannot be established must not be executed."""
    sidecar_url = f"{url}.sha256"
    fields = []
    try:
        req = urllib.request.Request(sidecar_url,
                                     headers={"User-Agent": f"zul-writer-skill/{SKILL_VERSION}"})
        with urllib.request.urlopen(req, timeout=60) as response:
            fields = response.read(4096).decode("utf-8", "replace").split()
    except Exception as e:
        raise Skipped(
            f"launcher {version} publishes no checksum to verify the download against: {e}\n"
            f"  {sidecar_url}",
            f"drop --launcher-version to use the pinned {LAUNCHER_VERSION}, or pass "
            "--launcher-jar <a jar you trust>",
        )
    digest = _valid_sha256(fields[0]) if fields else None
    if not digest:
        raise Skipped(
            f"the checksum published for launcher {version} is not a SHA-256:\n  {sidecar_url}",
            f"drop --launcher-version to use the pinned {LAUNCHER_VERSION}, or pass "
            "--launcher-jar <a jar you trust>",
        )
    return digest


def _valid_sha256(field: str):
    """A hex digest, lower-cased, or None — never a half-parsed value that would then be
    compared against a real one and silently never match."""
    digest = field.strip().lower()
    if len(digest) != 64 or digest.strip("0123456789abcdef"):
        return None
    return digest


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()
