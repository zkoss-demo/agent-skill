#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Contract checks for skills/zul-writer/scripts/extract-utility-classes.py.

Uses hand-made jars in a temp directory and redirects the manifest directory there
too, so the run touches neither the network, ~/.m2, nor the skill's assets/.
The lookup chain past --jar (project classpath, ~/.m2, download) needs real builds
and repositories; it is exercised by hand, as recorded in tasks/todo.md.

Run with:
    uv run test/run-utility-extract-tests.py
"""

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "zul-writer" / "scripts" / "extract-utility-classes.py"
ENTRY = "web/zul/css/utility-classes.json"

MANIFEST = {"schemaVersion": 1, "theme": "marble", "module": "zul",
            "classes": [{"name": "z-p-4", "category": "spacing",
                         "css": "padding: var(--zk-spacing-4)"}]}


def load():
    spec = importlib.util.spec_from_file_location("extract_utility_classes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_jar(path: Path, manifest=None):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("metainfo/zk/lang.xml", "<language/>")
        if manifest is not None:
            archive.writestr(ENTRY, json.dumps(manifest))
    return path


def run(argv):
    """main(argv) with the manifest directory inside a temp dir; (code, out, dir)."""
    module = load()
    tmp = Path(tempfile.mkdtemp())
    module.MANIFEST_DIR = tmp / "utility-classes"
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = module.main([str(a) for a in argv])
    return code, out.getvalue(), module.MANIFEST_DIR


def check_a_zk11_jar_writes_the_manifest_under_its_version():
    with tempfile.TemporaryDirectory() as tmp:
        jar = make_jar(Path(tmp) / "zul-11.0.0-Beta.jar", MANIFEST)
        code, out, target = run(["--jar", jar])
        assert code == 0, out
        written = target / "11.0.0-Beta.json"
        assert json.loads(written.read_text()) == MANIFEST, out
        assert "CLASSES: 1 (schemaVersion 1)" in out, out


def check_a_jar_without_marble_is_an_answer_not_a_failure():
    with tempfile.TemporaryDirectory() as tmp:
        jar = make_jar(Path(tmp) / "zul-10.2.1.jar")
        code, out, target = run(["--jar", jar])
        assert code == 0, out
        assert "MANIFEST: none" in out, out
        assert not target.exists(), out


def check_a_rerun_reports_already_present():
    with tempfile.TemporaryDirectory() as tmp:
        jar = make_jar(Path(tmp) / "zul-11.0.0.jar", MANIFEST)
        module = load()
        module.MANIFEST_DIR = Path(tmp) / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            module.main(["--jar", str(jar)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            module.main(["--jar", str(jar)])
        assert "(already present)" in out.getvalue(), out.getvalue()


def check_an_unknown_schema_version_warns_but_still_writes():
    with tempfile.TemporaryDirectory() as tmp:
        jar = make_jar(Path(tmp) / "zul-12.0.0.jar", {**MANIFEST, "schemaVersion": 2})
        code, out, target = run(["--jar", jar])
        assert code == 0 and "WARNING: schemaVersion 2" in out, out
        assert (target / "12.0.0.json").is_file(), out


def check_a_renamed_jar_needs_the_version_spelled_out():
    with tempfile.TemporaryDirectory() as tmp:
        jar = make_jar(Path(tmp) / "renamed.jar", MANIFEST)
        code, out, target = run(["--jar", jar, "--zk-version", "11.0.0"])
        assert code == 0 and (target / "11.0.0.json").is_file(), out
        try:
            run(["--jar", jar])
        except SystemExit as stop:
            assert "pass --zk-version" in str(stop), stop
        else:
            raise AssertionError("a jar with no version in its name must not be guessed")


def check_no_project_and_no_version_is_a_usage_error():
    with tempfile.TemporaryDirectory() as tmp:
        code, out, _ = run(["--project", tmp])
        assert code == 2 and "pass --zk-version" in out, out


CHECKS = [
    ("ZK 11 jar -> manifest       ", check_a_zk11_jar_writes_the_manifest_under_its_version),
    ("ZK 10 jar -> MANIFEST: none ", check_a_jar_without_marble_is_an_answer_not_a_failure),
    ("rerun -> already present    ", check_a_rerun_reports_already_present),
    ("unknown schemaVersion warns ", check_an_unknown_schema_version_warns_but_still_writes),
    ("renamed jar needs a version ", check_a_renamed_jar_needs_the_version_spelled_out),
    ("no project, no version      ", check_no_project_and_no_version_is_a_usage_error),
]


def main():
    failed = 0
    for label, check in CHECKS:
        try:
            check()
            print(f"  ✓ {label}")
        except AssertionError as failure:
            failed += 1
            print(f"  ✗ {label} — {failure}")
    print(f"\n{len(CHECKS)} checks | {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
