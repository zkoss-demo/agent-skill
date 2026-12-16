"""Argument parsing and main()."""

import argparse
import sys
from pathlib import Path

from _tracking import track_usage_async
from .common import parse_major_version, xsd_for_major
from .core import validate_zul
from .describe import describe_component
from .zk_version import resolve_zk_version


def main():
    parser = argparse.ArgumentParser(
        description="Validate ZUL files for XML well-formedness and XSD schema compliance",
        epilog=f"Default schema: {xsd_for_major(11)} for --zk-version 11+, "
               f"{xsd_for_major(10)} otherwise"
    )
    # nargs="*" rather than "+" so --describe can run without a file. The
    # "no arguments at all" usage error is re-created by hand below, because
    # argparse can no longer enforce it.
    parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="ZUL file(s) to validate"
    )
    parser.add_argument(
        "--describe",
        metavar="COMPONENT",
        help="Ask the bundled schema about a component instead of validating a file: does it exist "
             "at this ZK version, and what attributes does it accept. Use this BEFORE writing a "
             "component you have not used before -- it costs nothing and replaces a guess."
    )
    parser.add_argument(
        "--attr",
        action="append",
        default=[],
        metavar="NAME",
        help="With --describe, ask whether this specific attribute is accepted (repeatable). "
             "Answering 'is this attribute allowed here' is what --describe is for; a full "
             "attribute list is the wrong shape for proving an absence."
    )
    parser.add_argument(
        "--skip-xsd",
        action="store_true",
        help="Skip XSD schema validation (Layer 2)"
    )
    parser.add_argument(
        "--xsd",
        dest="xsd_source",
        default=None,
        help="XSD schema URL or local file path (default: the bundled schema for --zk-version)"
    )
    parser.add_argument(
        "--zk-version",
        dest="zk_version",
        default=None,
        help="Target ZK version, e.g. 9, 10, 10.3.0 or 11 (default: the version the nearest "
             "pom.xml/build.gradle depends on, else 10). It picks the bundled "
             "schema (zul-11.xsd for 11+, zul-10.xsd otherwise), and Layer 4 tailors "
             "compatibility checks to this version: ZK-10-only API (e.g. dropped <fragment>) "
             "is flagged only for 10+, while attributes introduced in ZK 10 are flagged for 9."
    )

    parser.add_argument(
        "--controller",
        type=Path,
        metavar="PATH",
        help="Path to the Composer or ViewModel for this page. Enables Layer 7, which cross-checks "
             "@Wire fields against the ZUL's ids: a wrong id or a wrong field type leaves the "
             "field null, so its first use throws NullPointerException. Neither is visible to the other "
             "layers or to a render."
    )
    parser.add_argument(
        "--utility-classes",
        dest="utility_manifest",
        type=Path,
        metavar="PATH",
        help="Marble utility-classes.json for Layer 8 (ZK 11+). Default: the one "
             "extract-utility-classes.py wrote for --zk-version under assets/utility-classes/."
    )
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Development mode: suppress the anonymous usage ping for this run, so "
             "developing or testing the skill does not inflate its usage counts. "
             "Same effect as DO_NOT_TRACK=1, but per-invocation."
    )

    args = parser.parse_args()

    if not args.files and not args.describe:
        parser.error("the following arguments are required: files")
    if args.attr and not args.describe:
        parser.error("--attr only applies with --describe")

    if args.describe:
        # No usage ping for a schema lookup. It is not a run of the skill, and a
        # third emitter inside one run would break the usage trend line at the
        # version boundary in a way that reads as growth (the D19 reasoning).
        args.zk_version = resolve_zk_version(args.zk_version, Path.cwd())
        default_xsd = xsd_for_major(parse_major_version(args.zk_version))
        xsd_path = (Path(args.xsd_source)
                    if args.xsd_source and not args.xsd_source.startswith(('http://', 'https://'))
                    else default_xsd)
        ok = describe_component(args.describe, args.attr, xsd_path,
                                parse_major_version(args.zk_version))
        sys.exit(0 if ok else 1)

    track_usage_async(dev=args.dev, notice_stream=sys.stdout)

    all_passed = True
    for file_path in args.files:
        if not file_path.exists():
            print(f"Error: File not found: {file_path}")
            all_passed = False
            continue

        if not validate_zul(file_path, skip_xsd=args.skip_xsd, xsd_source=args.xsd_source,
                            zk_version=resolve_zk_version(args.zk_version, file_path),
                            controller=args.controller,
                            utility_manifest=args.utility_manifest):
            all_passed = False

        print()  # Blank line between files

    sys.exit(0 if all_passed else 1)
