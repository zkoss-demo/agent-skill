#!/usr/bin/env python3
"""
Contract checks for skills/zul-writer/scripts/clarify.py.

clarify.py turns Step 1's question list into a decision the script makes: what the project
already answers is not asked, what the agent read out of the request is passed in, and only
the rest is printed as questions shaped for a question tool (2-4 options, header <= 12 chars).
These checks pin which questions survive for each kind of project, and that --unattended
applies the defaults instead of asking.

No browser, no network, no build. Run with:
    python3 test/run-clarify-tests.py
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from _harness import run_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
CLARIFY = REPO_ROOT / "skills" / "zul-writer" / "scripts" / "clarify.py"

POM = ('<project xmlns="http://maven.apache.org/POM/4.0.0"><dependencies>'
       '<dependency><groupId>org.zkoss.zk</groupId><artifactId>zkmax</artifactId>'
       '<version>{zk}</version></dependency>{extra}'
       '</dependencies></project>')
CHARTS_DEP = ('<dependency><groupId>org.zkoss.chart</groupId><artifactId>zkcharts</artifactId>'
              '<version>11.2.0.0</version></dependency>')
COMPACT_ZK_XML = ('<zk><library-property><name>org.zkoss.theme.marble.density</name>'
                  '<value>compact</value></library-property></zk>')
MVVM_PAGE = "<zk><window viewModel=\"@id('vm') @init('com.acme.OrderVM')\"/></zk>"
MVC_PAGE = '<zk><window apply="com.acme.OrderComposer"/></zk>'
REQUEST = ["--purpose", "form", "--data", "static", "--layout", "borderlayout"]


def pom(zk="10.3.0", extra=""):
    return POM.format(zk=zk, extra=extra)


def run(files, *args, target=""):
    """Write `files` into a temp project, run clarify.py on it, return the parsed JSON."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        result = subprocess.run([sys.executable, str(CLARIFY), str(root / target), *args],
                                capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


def asked(out):
    return [q["id"] for q in out["ask"]]


def check_a_fully_detected_project_asks_nothing():
    out = run({"pom.xml": pom(), "src/main/webapp/a.zul": MVVM_PAGE}, *REQUEST)
    assert out["ask"] == [], out
    assert out["answered"]["zk_version"] == {"value": "10.3.0", "source": "pom.xml"}, out
    assert out["answered"]["pattern"]["value"] == "mvvm", out
    assert "project" in out["answered"]["pattern"]["source"], out
    assert out["answered"]["purpose"]["source"] == "request", out


def check_no_build_file_asks_the_version():
    out = run({"page.zul": MVC_PAGE}, *REQUEST)
    assert "zk_version" in asked(out), out
    out = run({"page.zul": MVC_PAGE}, *REQUEST, "--zk-version", "11")
    assert "zk_version" not in asked(out), out
    assert out["answered"]["zk_version"]["value"] == "11", out


def check_a_build_file_version_beats_the_flag():
    out = run({"pom.xml": pom("9.6.4")}, *REQUEST, "--zk-version", "11")
    assert out["answered"]["zk_version"]["value"] == "9.6.4", out


def check_zk11_reminds_to_fetch_utility_classes():
    out = run({"pom.xml": pom("11.0.0")}, *REQUEST)
    assert any("marble-utility-classes" in n for n in out["notes"]), out
    out = run({"pom.xml": pom("10.3.0")}, *REQUEST)
    assert not any("marble-utility-classes" in n for n in out["notes"]), out


def check_a_mixed_project_asks_the_pattern_with_equal_weight():
    out = run({"pom.xml": pom(), "src/main/webapp/a.zul": MVVM_PAGE,
               "src/main/webapp/b.zul": MVC_PAGE}, *REQUEST)
    question = next(q for q in out["ask"] if q["id"] == "pattern")
    labels = [o["label"] for o in question["options"]]
    assert sorted(labels) == ["MVC", "MVVM"], labels
    assert not any("ecommend" in o["label"] + o["description"] for o in question["options"]), question


def check_the_edited_page_settles_the_pattern():
    out = run({"pom.xml": pom(), "src/main/webapp/a.zul": MVC_PAGE,
               "src/main/webapp/b.zul": MVVM_PAGE}, *REQUEST, target="src/main/webapp/a.zul")
    assert "pattern" not in asked(out), out
    assert out["answered"]["pattern"] == {"value": "mvc", "source": "page"}, out


def check_the_request_answers_the_pattern():
    out = run({"pom.xml": pom(), "src/main/webapp/a.zul": MVVM_PAGE}, *REQUEST, "--pattern", "mvc")
    assert out["answered"]["pattern"] == {"value": "mvc", "source": "request"}, out


def check_request_questions_are_asked_when_not_passed():
    out = run({"pom.xml": pom(), "src/main/webapp/a.zul": MVVM_PAGE})
    assert {"purpose", "data", "layout"} <= set(asked(out)), out


def check_every_question_fits_a_question_tool():
    out = run({"page.zul": MVC_PAGE}, "--charts", "--dense")
    assert len(out["ask"]) >= 6, out
    for q in out["ask"]:
        assert 2 <= len(q["options"]) <= 4, q
        assert 0 < len(q["header"]) <= 12, q
        assert q["question"].endswith("?"), q
        assert all(o["label"] and o["description"] for o in q["options"]), q


def check_charts_are_asked_only_when_needed_and_missing():
    assert "charts" not in asked(run({"pom.xml": pom()}, *REQUEST)), "asked without --charts"
    assert "charts" in asked(run({"pom.xml": pom()}, *REQUEST, "--charts"))
    out = run({"pom.xml": pom(extra=CHARTS_DEP)}, *REQUEST, "--charts")
    assert "charts" not in asked(out), out
    assert out["answered"]["charts"]["value"].startswith("11.2.0.0"), out


def check_density_is_asked_only_for_a_dense_page_not_yet_compact():
    assert "density" not in asked(run({"pom.xml": pom()}, *REQUEST))
    assert "density" in asked(run({"pom.xml": pom()}, *REQUEST, "--dense"))
    out = run({"pom.xml": pom(), "src/main/webapp/WEB-INF/zk.xml": COMPACT_ZK_XML},
              *REQUEST, "--dense")
    assert "density" not in asked(out), out


def check_unattended_applies_the_documented_defaults():
    out = run({"page.zul": "<zk/>"}, "--unattended", "--charts", "--dense")
    assert out["ask"] == [], out
    used = {d["id"]: d["value"] for d in out["defaults_used"]}
    assert used == {"zk_version": "10", "pattern": "mvc", "data": "static",
                    "charts": "do not add", "density": "keep"}, used
    assert sorted(u["id"] for u in out["unresolved"]) == ["layout", "purpose"], out


def check_unattended_follows_a_unanimous_project():
    out = run({"pom.xml": pom(), "src/main/webapp/a.zul": MVVM_PAGE}, *REQUEST, "--unattended")
    assert out["answered"]["pattern"]["value"] == "mvvm", out
    assert out["defaults_used"] == [], out


def check_questions_are_batched_for_a_question_tool():
    out = run({"page.zul": MVC_PAGE}, "--charts", "--dense")
    assert [i for batch in out["batches"] for i in batch] == asked(out), out
    assert all(1 <= len(batch) <= 4 for batch in out["batches"]), out["batches"]
    assert len(out["batches"]) == 2, out["batches"]


def check_instructions_forbid_rewording_and_name_the_report_duty():
    out = run({"page.zul": MVC_PAGE}, *REQUEST)
    text = " ".join(out["instructions"])
    assert "do not reword" in text and "(Recommended)" in text, out["instructions"]
    assert "final report" not in text, out["instructions"]
    out = run({"page.zul": MVC_PAGE}, "--unattended")
    assert out["instructions"] == ["Nobody is asked. Name every entry of `defaults_used` "
                                   "in the final report."], out["instructions"]
    assert run({"pom.xml": pom(), "src/main/webapp/a.zul": MVVM_PAGE}, *REQUEST)["instructions"] == []


def check_the_edition_is_answered_from_the_build_file():
    zkex = POM.format(zk="10.3.0", extra="").replace("zkmax", "zkex")
    assert run({"pom.xml": pom()}, *REQUEST)["answered"]["edition"] == {"value": "ee", "source": "build file"}
    assert run({"pom.xml": zkex}, *REQUEST)["answered"]["edition"]["value"] == "pe"
    assert run({"page.zul": MVC_PAGE}, *REQUEST)["answered"]["edition"]["value"] == "unknown"


CHECKS = [
    ("fully detected -> no ask    ", check_a_fully_detected_project_asks_nothing),
    ("no build file -> ask version", check_no_build_file_asks_the_version),
    ("build version beats flag    ", check_a_build_file_version_beats_the_flag),
    ("ZK 11 -> utility-class note ", check_zk11_reminds_to_fetch_utility_classes),
    ("mixed -> ask, equal weight  ", check_a_mixed_project_asks_the_pattern_with_equal_weight),
    ("edited page sets pattern    ", check_the_edited_page_settles_the_pattern),
    ("request sets pattern        ", check_the_request_answers_the_pattern),
    ("request questions asked     ", check_request_questions_are_asked_when_not_passed),
    ("fits a question tool        ", check_every_question_fits_a_question_tool),
    ("charts only when needed     ", check_charts_are_asked_only_when_needed_and_missing),
    ("density only when dense     ", check_density_is_asked_only_for_a_dense_page_not_yet_compact),
    ("unattended -> defaults      ", check_unattended_applies_the_documented_defaults),
    ("unattended follows project  ", check_unattended_follows_a_unanimous_project),
    ("questions are batched       ", check_questions_are_batched_for_a_question_tool),
    ("instructions printed        ", check_instructions_forbid_rewording_and_name_the_report_duty),
    ("edition answered            ", check_the_edition_is_answered_from_the_build_file),
]


if __name__ == "__main__":
    sys.exit(run_checks(CHECKS))
