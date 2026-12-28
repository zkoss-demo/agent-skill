"""validate_zul(): runs every layer over one file and prints the verdicts."""

from pathlib import Path

from _project import controller_files, nearest_build_file, page_controllers
from .attributes import validate_attribute_placement
from .authoring import check_authoring_rules, find_inline_styles
from .common import parse_major_version, xsd_for_major
from .controller import check_controller_contract, validate_controller_wiring
from .runtime import validate_runtime_semantics
from .utility import (extract_utility_manifest, find_unknown_button_variants,
                      find_unknown_utility_classes, find_utility_manifest,
                      find_vstack_hidden_siblings, load_utility_inputs)
from .version import find_version_advisories, project_edition, validate_version_compatibility
from .xml_layers import collect_element_names, inject_default_namespace, validate_xml_wellformedness, validate_xsd_schema, wrap_fragment_in_zk


# Layer 7 stays silent wherever it cannot be certain, so its PASS says what that covers.
CONTROLLER_PASS_CAVEAT = ("not checked: non-#id selectors, base-class and collection fields, "
                          "component families that inherit one another, pages with <include>, "
                          "@global-command")


def _run_layer(label: str, check, *args) -> bool:
    """Run one pass/fail layer: print "<label>... " before the check, then its verdict and,
    on failure, each error indented beneath it. Returns whether the layer passed."""
    print(f"{label}... ", end="")
    is_valid, errors = check(*args)
    if is_valid:
        print("✓ PASS")
        return True
    print("✗ FAIL")
    for error in errors:
        print(f"  {error}")
    return False


def _resolve_utility_manifest(zul: Path, zk_version: str,
                              explicit: Path | None) -> tuple[Path | None, str]:
    """The Marble utility manifest Layers 5 and 8 read: (path, "") or (None, why missing)."""
    manifest = explicit or find_utility_manifest(zk_version)
    if manifest is not None:
        return manifest, ""
    return extract_utility_manifest(zul, zk_version)


def _suggest_controller_flag(zul: Path) -> None:
    """Layer 7 did not run: name the controller source the page points at, so the
    cross-check is not skipped for want of a path."""
    build = nearest_build_file(zul.resolve().parent)
    root = build.parent if build else zul.resolve().parent
    for class_name in page_controllers(zul):
        source, _ = controller_files(root, class_name)
        if source:
            print(f"Layer 7: not run -- add --controller {source}")
            return


def validate_zul(file_path: Path, skip_xsd: bool = False, xsd_source: str | None = None,
                 zk_version: str = "10", controller: Path | None = None,
                 utility_manifest: Path | None = None) -> bool:
    """
    Validate a ZUL file through all validation layers.

    xsd_source defaults to the bundled schema for zk_version's major version.

    Returns:
        True if all validations pass, False otherwise
    """
    default_xsd = xsd_for_major(parse_major_version(zk_version))
    if xsd_source is None:
        xsd_source = str(default_xsd)
    print(f"Validating: {file_path}")
    print("-" * 50)

    all_valid = True

    # active_path is what downstream layers validate. It becomes a <zk>-wrapped
    # temp copy when the input is a legal-but-multi-root ZUL fragment.
    active_path = file_path
    wrapped_path = None

    # Layer 1: XML Well-formedness
    print("Layer 1: XML Well-formedness... ", end="")
    is_valid, error = validate_xml_wellformedness(file_path)
    if is_valid:
        print("✓ PASS")
    else:
        # A multi-root ZUL fragment isn't well-formed standalone but is legal
        # ZUL; retry after wrapping it in a single <zk> root.
        wrapped_path = wrap_fragment_in_zk(file_path)
        if wrapped_path and validate_xml_wellformedness(wrapped_path)[0]:
            print("✓ PASS (fragment wrapped in <zk> for validation)")
            active_path = wrapped_path
        else:
            print("✗ FAIL")
            print(f"  {error}")
            if wrapped_path:
                wrapped_path.unlink(missing_ok=True)
            # Skip remaining layers if XML is malformed
            return False

    # For Layer 2 & 3: inject default ZK namespace if not declared
    # (ZK treats http://www.zkoss.org/2005/zul as implicit default)
    ns_injected_path = inject_default_namespace(active_path) if not skip_xsd else None
    schema_file = ns_injected_path or active_path

    try:
        # Layer 2: XSD Schema Validation, Layer 3: Attribute Placement Check
        if skip_xsd:
            print("Layer 2: XSD Schema Validation... SKIPPED")
            print("Layer 3: Attribute Placement... SKIPPED")
        else:
            all_valid &= _run_layer("Layer 2: XSD Schema Validation",
                                    validate_xsd_schema, schema_file, xsd_source)
            xsd_path = Path(xsd_source) if not xsd_source.startswith(('http://', 'https://')) else default_xsd
            all_valid &= _run_layer("Layer 3: Attribute Placement",
                                    validate_attribute_placement, schema_file, xsd_path)
    finally:
        if ns_injected_path:
            ns_injected_path.unlink(missing_ok=True)

    # Layer 4: Version Compatibility (runs for every target ZK version)
    major = parse_major_version(zk_version)
    # Echo the raw --zk-version beside the number it was reduced to, whenever the two differ.
    # Six independent runs of this skill passed six different spellings of the same version
    # ('10.3.0', '10.3.0.1-Eval', ...) and every one of them guessed at what the flag does with
    # the tail, because this line printed only the outcome. The input and its interpretation
    # side by side answer that where it is actually being asked; a sentence in the workflow
    # would only be read by whoever went looking for it.
    parsed_from = "" if zk_version.strip() == str(major) else f' (major version from "{zk_version}")'
    print(f"Layer 4: ZK {major} Compatibility{parsed_from}... ", end="")
    version_ok, version_errors = validate_version_compatibility(active_path, major)
    version_notes = find_version_advisories(active_path, major, project_edition(file_path))
    if not version_ok:
        print("✗ FAIL")
    elif version_notes:
        print(f"⚠ {len(version_notes)} advisory")
    else:
        print("✓ PASS")
    all_valid &= version_ok
    for error in version_errors if not version_ok else ():
        print(f"  {error}")
    for note in version_notes:
        print(f"  (advisory) {note}")

    # Layer 5 and Layer 8 read the same manifest, so it is resolved once, up front.
    manifest, why_missing = (_resolve_utility_manifest(file_path, zk_version, utility_manifest)
                             if major >= 11 else (None, ""))

    # Layer 5: Inline Styles (advisory -- reports, never fails; see find_inline_styles)
    print("Layer 5: Inline Styles... ", end="")
    inline_styles = find_inline_styles(active_path, load_utility_inputs(manifest))
    if not inline_styles:
        print("✓ PASS")
    else:
        plural = "s" if len(inline_styles) > 1 else ""
        print(f"⚠ {len(inline_styles)} inline style attribute{plural} (advisory)")
        for note in inline_styles:
            print(f"  {note}")
        print("  Each line is a defect to fix, not noise: move these declarations into the "
              "page's <style> block as a class and attach it with sclass.")

    # Layer 6: Runtime Semantics
    all_valid &= _run_layer("Layer 6: Runtime Semantics", validate_runtime_semantics, active_path)

    # Layer 7: Controller Cross-Check -- only when a controller is named; without one the
    # default output gains a single line, and only when the page names a controller source.
    if controller is None:
        _suggest_controller_flag(file_path)
    else:
        print("Layer 7: Controller Cross-Check... ", end="")
        if not controller.exists():
            print("✗ FAIL")
            print(f"  Controller not found: {controller}")
            all_valid = False
        else:
            xsd_path = (Path(xsd_source) if not xsd_source.startswith(('http://', 'https://'))
                        else default_xsd)
            element_names = collect_element_names(xsd_path)
            if element_names is None:
                print("SKIPPED (lxml unavailable)")
            else:
                is_valid, errors = validate_controller_wiring(active_path, controller, element_names)
                contract_errors, contract_advisories = check_controller_contract(active_path, controller)
                errors = errors + contract_errors
                if not errors and not contract_advisories:
                    print(f"✓ PASS ({CONTROLLER_PASS_CAVEAT})")
                elif not errors:
                    print(f"⚠ {len(contract_advisories)} advisory")
                else:
                    print("✗ FAIL")
                    all_valid = False
                for error in errors:
                    print(f"  {error}")
                for note in contract_advisories:
                    print(f"  (advisory) {note}")

    # Layer 8: Marble utility classes -- ZK 11+ only, so the output shape for
    # every earlier target stays what it has always been. Advisory, never fails.
    if major >= 11:
        print("Layer 8: Utility Classes... ", end="")
        element_names = collect_element_names(default_xsd)
        notes, footer = (find_unknown_button_variants(active_path)
                         + find_vstack_hidden_siblings(active_path)), []
        if manifest is None:
            status = f"SKIPPED name check ({why_missing})"
        elif element_names is None:
            status = "SKIPPED name check (lxml unavailable)"
        else:
            unknown = find_unknown_utility_classes(active_path, manifest, element_names)
            notes = unknown + notes
            status = manifest.name
            if unknown:
                footer.append("Use only names from the manifest's \"name\" field, or define the "
                              "class in the page's <style> block.")
        if not notes:
            print(f"✓ PASS ({status})" if manifest is not None and element_names is not None
                  else status)
        else:
            print(f"⚠ {len(notes)} advisory ({status})")
            for note in notes + footer:
                print(f"  {note}")

    # Layer 9: Authoring rules -- errors fail the run, advisories never do.
    print("Layer 9: Authoring Rules... ", end="")
    rule_errors, rule_advisories = check_authoring_rules(active_path)
    if not rule_errors and not rule_advisories:
        print("✓ PASS")
    else:
        if rule_errors:
            print("✗ FAIL")
            all_valid = False
        else:
            print(f"⚠ {sum(1 for a in rule_advisories if not a.startswith('  '))} advisory")
        for note in rule_errors:
            print(f"  {note}")
        for note in rule_advisories:
            print(f"  (advisory) {note}" if not note.startswith("  ") else f"  {note}")

    if wrapped_path:
        wrapped_path.unlink(missing_ok=True)

    print("-" * 50)
    if all_valid:
        print("Result: ✓ All validations passed")
    else:
        print("Result: ✗ Validation failed")

    return all_valid
