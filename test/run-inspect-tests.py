#!/usr/bin/env python3
"""
Contract checks for skills/zul-writer/scripts/inspect-project.py.

The script replaces Step 1's "open pom.xml and look": every fact it prints is one the
agent used to read out of the build file, zk.xml or the page itself. So the checks pin
what each line says for a project that has the fact, and what it says when it does not.

No browser, no network, no build. Run with:
    python3 test/run-inspect-tests.py
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from _harness import run_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "skills" / "zul-writer" / "scripts"
INSPECT = SCRIPTS / "inspect-project.py"

POM = ('<project xmlns="http://maven.apache.org/POM/4.0.0"><properties>'
       '<zk.version>10.3.0</zk.version><charts.version>11.2.0.0</charts.version></properties>'
       '<dependencies>'
       '<dependency><groupId>org.zkoss.zk</groupId><artifactId>zkmax</artifactId>'
       '<version>${zk.version}</version></dependency>'
       '<dependency><groupId>org.zkoss.chart</groupId><artifactId>zkcharts</artifactId>'
       '<version>${charts.version}</version></dependency>'
       '<dependency><groupId>org.zkoss.theme</groupId><artifactId>iceblue_c</artifactId>'
       '<version>10.0.0</version></dependency>'
       '</dependencies></project>')
ZK_XML = ('<zk><library-property><name>org.zkoss.theme.marble.density</name>'
          '<value>compact</value></library-property>'
          '<library-property>\n <name>org.zkoss.theme.preferred</name>\n'
          ' <value>iceblue_c</value>\n</library-property></zk>')
MVVM_PAGE = "<zk><window viewModel=\"@id('vm') @init('com.acme.OrderVM')\"/></zk>"
MVC_PAGE = '<zk><window apply="com.acme.OrderComposer, com.acme.Audit"/></zk>'


def run(files, *args, target=""):
    """Write `files` (relative path -> text) into a temp project and inspect it."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in files.items():
            if not isinstance(text, str):
                continue
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        hook = files.get("__hook__")
        if callable(hook):
            hook(root)
        result = subprocess.run(
            [sys.executable, str(INSPECT), str(root / target), *args],
            capture_output=True, text=True, timeout=60)
    return result.stdout + result.stderr, result.returncode


def check_build_file_facts():
    out, code = run({"pom.xml": POM, "src/main/webapp/WEB-INF/zk.xml": ZK_XML})
    assert code == 0, out
    assert "ZK_VERSION: 10.3.0 (from pom.xml)" in out, out
    assert "ZK_EDITION: ee (zkmax)" in out, out
    assert "ZKCHARTS: 11.2.0.0 (from pom.xml)" in out, out
    assert "THEME: iceblue_c (from src/main/webapp/WEB-INF/zk.xml" in out, out
    assert "DENSITY: compact (from src/main/webapp/WEB-INF/zk.xml)" in out, out
    assert "WEBAPP: src/main/webapp" in out, out


def check_a_bare_project_says_what_is_missing():
    pom = POM.replace("zkmax", "zul")
    pom = pom[:pom.index("<dependency><groupId>org.zkoss.chart")] + "</dependencies></project>"
    out, _ = run({"pom.xml": pom})
    assert "ZK_EDITION: ce" in out, out
    assert "ZKCHARTS: none" in out, out
    assert "DENSITY: not set" in out, out
    assert "THEME: default" in out, out


def check_no_build_file_falls_back_to_the_validator_default():
    out, code = run({"page.zul": MVC_PAGE})
    assert "PROJECT: none" in out, out
    assert "ZK_VERSION: 10 (default" in out, out
    assert code == 0, out


def check_gradle_coordinates():
    out, _ = run({"build.gradle": 'dependencies {\n implementation "org.zkoss.zk:zkex:$zkVer"\n'
                                  ' implementation "org.zkoss.chart:zkcharts:12.0.0.0"\n}\n',
                  "gradle.properties": "zkVer=9.6.4\n"})
    assert "ZK_VERSION: 9.6.4 (from build.gradle)" in out, out
    assert "ZK_EDITION: pe (zkex)" in out, out
    assert "ZKCHARTS: 12.0.0.0 (from build.gradle)" in out, out


def check_the_pattern_scan_is_included():
    out, _ = run({"pom.xml": POM, "src/main/webapp/a.zul": MVVM_PAGE,
                  "src/main/webapp/b.zul": MVVM_PAGE})
    assert "PATTERN: mvvm (MVC 0, MVVM 2)" in out, out
    assert "USE: mvvm" in out, out


def check_a_page_names_its_controllers_and_their_files():
    src = "src/main/java/com/acme/OrderComposer.java"
    out, _ = run({"pom.xml": POM, "src/main/webapp/a.zul": MVC_PAGE,
                  src: "package com.acme; public class OrderComposer {}"},
                 target="src/main/webapp/a.zul")
    assert "PAGE_PATTERN: mvc" in out, out
    assert "CONTROLLER: com.acme.OrderComposer" in out, out
    assert f"SOURCE: {src}" in out, out
    assert "CLASS: not compiled" in out, out
    assert "CONTROLLER: com.acme.Audit" in out and "SOURCE: not found" in out, out


def check_a_stale_class_is_named():
    src = "src/main/java/com/acme/OrderVM.java"
    cls = "target/classes/com/acme/OrderVM.class"

    def age_the_class(root):
        old = time.time() - 3600
        os.utime(root / cls, (old, old))

    files = {"pom.xml": POM, "src/main/webapp/a.zul": MVVM_PAGE, src: "class OrderVM {}",
             cls: "", "__hook__": age_the_class}
    out, _ = run(files, target="src/main/webapp/a.zul")
    assert "PAGE_PATTERN: mvvm" in out, out
    assert f"CLASS: {cls} (STALE" in out, out
    del files["__hook__"]
    out, _ = run(files, target="src/main/webapp/a.zul")
    assert f"CLASS: {cls} (up to date)" in out, out


def check_zkcharts_release_is_read_from_metadata():
    sys.path.insert(0, str(SCRIPTS))
    import importlib.util
    spec = importlib.util.spec_from_file_location("inspect_project", INSPECT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    xml = ("<metadata><versioning><release>13.1.1.0-Eval</release><versions>"
           "<version>1.0</version></versions></versioning></metadata>")
    assert module.release_from_metadata(xml) == "13.1.1.0-Eval"
    assert module.release_from_metadata("<metadata/>") is None


def check_preview_warns_about_a_stale_controller():
    """The same lookup feeds preview-zul.py's WARNINGS under --run-controllers."""
    sys.path.insert(0, str(SCRIPTS))
    from preview.cli import stale_controller_warnings
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in {"pom.xml": POM, "src/main/webapp/a.zul": MVVM_PAGE,
                           "src/main/java/com/acme/OrderVM.java": "class OrderVM {}",
                           "target/classes/com/acme/OrderVM.class": ""}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        page = root / "src/main/webapp/a.zul"
        assert stale_controller_warnings(page) == []
        old = time.time() - 3600
        os.utime(root / "target/classes/com/acme/OrderVM.class", (old, old))
        found = stale_controller_warnings(page)
        assert len(found) == 1 and "com.acme.OrderVM" in found[0] and "rebuild" in found[0], found


CHECKS = [
    ("preview stale warning       ", check_preview_warns_about_a_stale_controller),
    ("build file facts            ", check_build_file_facts),
    ("bare project says missing   ", check_a_bare_project_says_what_is_missing),
    ("no build file -> default    ", check_no_build_file_falls_back_to_the_validator_default),
    ("gradle coordinates          ", check_gradle_coordinates),
    ("pattern scan included       ", check_the_pattern_scan_is_included),
    ("page -> controller files    ", check_a_page_names_its_controllers_and_their_files),
    ("stale .class named          ", check_a_stale_class_is_named),
    ("zkcharts release parsed     ", check_zkcharts_release_is_read_from_metadata),
]


if __name__ == "__main__":
    sys.exit(run_checks(CHECKS))
