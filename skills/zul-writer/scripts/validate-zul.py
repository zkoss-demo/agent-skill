#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["lxml"]
# ///
"""
ZUL File Validator

Validates ZUL files for:
  Layer 1: XML well-formedness (no dependencies)
  Layer 2: XSD schema validation (requires lxml)
  Layer 3: Attribute placement check (requires lxml) - catches misplaced
           attributes that XSD's anyAttribute wildcard allows through
  Layer 4: Version compatibility checks for the target ZK version
           (removed/deprecated API; ZK-10-only API on ZK 9 targets)
  Layer 5: Inline style advisory (never fails) - static style="..." attributes
           that belong in a <style> class attached with sclass
  Layer 6: Runtime semantics - markup that is legal by every static measure and
           still throws while the page is being built (a literal selectedIndex
           pointing past the items that exist)
  Layer 7: Controller cross-check (only with --controller) - @Wire fields against
           the ZUL's ids: a wrong id or a wrong field type leaves the field null
           (ZK skips a component of the wrong type), so its first use throws
           NullPointerException
           -- plus @command names the ViewModel lacks, and doAfterCompose without super
  Layer 8: Marble utility classes (ZK 11+ only, advisory) - z-* names in sclass
           that the target version's utility-classes.json does not list, so they
           style nothing (runs extract-utility-classes.py itself when no list
           exists yet), and z-vstack-* containers with a child that can be hidden
  Layer 9: Authoring rules - markup certain to break (an icon class on <label>,
           a duplicate id in one ID space, literal rows beside a model) fails;
           conventions (one <style>, one pattern, ZK components over native
           tables) are advisory

Also provides --describe, which queries the bundled schema instead of validating
a file: does this component exist at this ZK version, and does it accept this
attribute. Asking before writing costs nothing; finding out afterwards costs a
render round.

Recommended invocation is `uv run validate-zul.py ...`: uv reads the PEP 723
inline metadata above and provides `lxml` in an ephemeral environment, so no
manual dependency setup is needed. When run with a plain interpreter,
ensure_lxml() self-installs lxml as a fallback.

Note: ZK's official XSD may have issues. This script defaults to the revised
local schema for the target major version: ../assets/zul-11.xsd for ZK 11+,
../assets/zul-10.xsd otherwise. Use --xsd to override it.

CODE LAYOUT. This file is only the entry point; the layers live in the `validate/` package
beside it, one module per concern.

  validate/cli.py          argument parsing and main()
  validate/core.py         validate_zul(): runs every layer over one file
  validate/xml_layers.py   Layers 1-2     validate/attributes.py  Layer 3
  validate/version.py      Layer 4        validate/runtime.py     Layer 6
  validate/controller.py   Layer 7        validate/utility.py     Layer 8
  validate/authoring.py    Layers 5 and 9
  validate/describe.py     --describe
  validate/zk_version.py   the target version, from pom.xml / build.gradle
  validate/common.py       schema location, ZK namespace, ensure_lxml()
  validate/tracking.py     anonymous usage count (the only script that sends one)
  _project.py              nearest pom.xml / build.gradle (shared with preview-zul.py)
"""

import sys
from pathlib import Path

# The `validate` package and the `_skill_meta` module beside it (which reads the version
# from SKILL.md's frontmatter, so it is written down once for the whole skill) are both
# imported from this script's own directory. sys.path[0] is normally that directory, but
# PYTHONSAFEPATH=1 (and python -P) removes it -- without this line the imports would fail
# there and take the whole run with it.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate.cli import main  # noqa: E402


if __name__ == "__main__":
    main()
