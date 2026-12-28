"""Layer 4: version compatibility for the target ZK version."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from _project import build_dependencies, nearest_build_file, zk_edition
from .common import xsd_for_major
from .utility import find_button_variants_before_zk11
from .xml_layers import collect_element_names


REMOVED_ATTRIBUTES = {
    "autostart": (["audio"], "Deprecated since 7.0.0, use \"autoplay\" attribute instead."),
    "widths": (["box", "hbox", "vbox"], "Deprecated since 5.0.0, put <cell width> inside instead."),
    "heights": (["box", "hbox", "vbox"], "Deprecated since 5.0.0, put <cell height> inside instead."),
    "timeZone": (["calendar"], "Deprecated since 5.0.5, please remove it."),
    "border": (["captcha"], "Deprecated since 5.0.4, use \"frame\" attribute instead."),
    "align": (["div", "grid", "iframe", "image"], "Deprecated since 5.0/6.0. Use CSS instead: text-align: left|right, in a class attached with sclass"),
    "compact": (["datebox"], "Deprecated since 5.0.0, please remove it."),
    "maxsize": (["fileupload"], "Deprecated since 5.0.0, specified it in \"upload\" attribute e.g. upload=\"maxsize=1024\""),
    "number": (["fileupload"], "Deprecated since 5.0.0, specified it in \"upload\" attribute"),
    "native": (["fileupload"], "Deprecated since 5.0.0, specified it in \"upload\" attribute e.g. upload=\"native\""),
    "fixedLayout": (["grid", "listbox", "tree"], "Since 5.0.0, use \"sizedByContent\" attribute instead."),
    "legend": (["groupbox"], "Deprecated since 6.0, please remove it."),
    "hspace": (["image"], "Deprecated since 6.0.0. Use CSS instead: margin-left/margin-right, in a class attached with sclass"),
    "vspace": (["image"], "Deprecated since 6.0.0. Use CSS instead: margin-top/margin-bottom, in a class attached with sclass"),
    "hyphen": (["label"], "Deprecated since 5.0.0. Use CSS instead: overflow-wrap: break-word, in a class attached with sclass"),
    "flex": (["center", "east", "north", "south", "west"], "Deprecated since 6.0.2, use hflex or vflex on child components instead"),
    "preloadSize": (["grid", "listbox"], "Deprecated since 5.0.8, use <custom-attributes org.zkoss.zul.listbox.preloadSize=\"\"> or <custom-attributes org.zkoss.zul.grid.preloadSize=\"\" instead."),
    "checkable": (["listitem", "treeitem"], "Deprecated since 8.0.0, please use selectable"),
    "framable": (["panel"], "Deprecated since 5.0.6, use \"border\" attribute instead."),
    "spans": (["row", "group", "groupfoot"], "Deprecated since 5.0.0, use <cell colspan> instead."),
    "type": (["script"], "Deprecated since 5.0.0, text/javascript is always assumed, please remove it."),
    "dynamic": (["style"], "Deprecated since 5.0.0, it is decided by ZK automatically, please remove it."),
    "treeitemRenderer": (["tree"], "Deprecated since 5.0.6, replaced with \"itemRenderer\" attribute"),
    "defaultActionOnShow": (["window"], "Deprecated since 5.0.0, replaced with \"action\" attribute."),
    "src": (["a", "button", "caption", "checkbox", "comboitem", "fisheye", "footer", "listfooter", "treefooter", "auheader", "column", "listheader", "treecol", "listcell", "menu", "menuitem", "nav", "navitem", "orgnode", "tab", "treecell"], "Deprecated since 3.5.0, use \"image\" instead.")
}

# Components removed in a given ZK major version. The int is the earliest
# major version in which the component no longer exists; it is only flagged
# for targets at or above that version (e.g. <fragment> is valid in ZK 9).
REMOVED_COMPONENTS = {
    "fragment": (10, "Removed since 10.2.0, use the new Client MVVM (client-bind.jar) library instead")
}

# What to write instead of a ZK 11 component on an older target (the table in
# references/ui-to-component-mapping.md). A component absent here has no fallback to name.
ZK11_COMPONENT_FALLBACKS = {
    "chip": '<label sclass="..."> plus CSS',
    "badge": '<label sclass="..."> plus CSS',
    "breadcrumb": "<hlayout> of <a> links and separators",
    "breadcrumbitem": "<hlayout> of <a> links and separators",
    "daterangebox": "two <datebox> components",
}


def components_added_in_zk11() -> set[str]:
    """Lower-cased names the bundled ZK 11 schema declares and the ZK 10 one does not;
    empty when lxml is unavailable."""
    newer, older = collect_element_names(xsd_for_major(11)), collect_element_names(xsd_for_major(10))
    if newer is None or older is None:
        return set()
    return {name.lower() for name in newer - older}


def added_in_zk11_message(component: str, major: int) -> str:
    """Why `component` is unusable on a ZK `major` target, plus the fallback when one is known."""
    message = f"<{component}> was added in ZK 11 and is not available in ZK {major}."
    fallback = ZK11_COMPONENT_FALLBACKS.get(component.lower())
    return f"{message} Use {fallback} instead." if fallback else message


# The lowest edition that ships each component the CE does not. Read from the component
# registries of ZK 11 master, ~/Documents/workspace/ZK10/zkcml/{zkex,zkmax}/src/main/resources/
# metainfo/zk/lang-addon.xml. The EE list leaves out slider, tab, grid, listbox and tree, which
# the CE also defines (the EE only adds molds to them).
EDITION_RANK = {"ce": 0, "pe": 1, "ee": 2}
COMPONENT_EDITIONS = {
    **dict.fromkeys("""
        colorbox columnchildren columnlayout detail fisheyebar fisheye group groupfoot
        jasperreport listgroup listgroupfoot rangeslider sliderbuttons pdfviewer
    """.split(), "pe"),
    **dict.fromkeys("""
        biglistbox cardlayout chosenbox coachmark dropupload nav navbar navitem navseparator
        portallayout portalchildren rowchildren rowlayout scrollview tablechildren tablelayout
        tbeditor timepicker splitlayout video camera barcode barcodescanner goldenlayout
        goldenpanel organigram orgchildren orgitem orgnode signature cropper drawer searchbox
        multislider anchornav stepbar step linelayout lineitem cascader daterangebox
    """.split(), "ee"),
}


def required_edition(component: str) -> str | None:
    """"pe" or "ee" for a component that needs it, None for one the CE ships or one the
    registries above do not list."""
    return COMPONENT_EDITIONS.get(component.lower())


# Attributes introduced in ZK 10.x that do NOT exist in ZK 9. Flagged only
# when validating against a pre-10 target so ZK 9 pages don't silently use
# ZK-10-only API against the bundled 10.x schema. Verified against the ZK
# component reference (supported-since markers); component-gated to avoid
# false positives on same-named attributes elsewhere.
NEW_IN_ZK10_ATTRIBUTES = {
    "accept": (["dropupload"], "Introduced in ZK 10.0.0; not available in ZK 9."),
    "responsive": (["grid"], "Introduced in ZK 10.4.0 (EE); not available in ZK 9."),
    "responsiveColumns": (["grid"], "Introduced in ZK 10.4.0 (EE); not available in ZK 9."),
    "responsiveVisible": (["column"], "Introduced in ZK 10.4.0 (EE); not available in ZK 9."),
}




def project_edition(file_path: Path) -> tuple[str, str] | None:
    """(edition, the build file it was read from) for the project around the page, or None
    when there is no build file or it declares no org.zkoss.zk dependency."""
    build = nearest_build_file(file_path.resolve().parent)
    found = zk_edition(build_dependencies(build)) if build else None
    return (found[0], build.name) if found else None


def _declared_component_names(file_path: Path) -> set[str]:
    """Names the page defines itself with <?component name="..."?>; they shadow a built-in."""
    text = file_path.read_text(encoding="utf-8", errors="replace")
    return {name.lower() for name in re.findall(r'<\?component\s[^>]*?\bname\s*=\s*["\']([\w-]+)', text)}


ZUL_NAMESPACE_PREFIX = "{http://www.zkoss.org/2005/zul}"


def _is_zul_element(elem) -> bool:
    """A ZK component: a tag with no namespace or the ZUL one, not a native <n:video>."""
    return isinstance(elem.tag, str) and (not elem.tag.startswith("{")
                                          or elem.tag.startswith(ZUL_NAMESPACE_PREFIX))


def find_edition_mismatches(file_path: Path, major: int,
                            edition: tuple[str, str] | None) -> list[str]:
    """
    Layer 4 (advisory): a component that needs a higher ZK edition than the project's build
    file declares (zkmax is EE, zkex PE, the rest CE): `edition` is project_edition()'s answer.
    Nothing is said when the edition is unknown, for a component the page defines itself, for a namespaced (native) element, or
    for a component the target version lacks altogether -- that error is already reported.
    """
    if edition is None:
        return []
    project, build_name = edition
    unavailable = components_added_in_zk11() if major < 11 else set()
    own = _declared_component_names(file_path)
    try:
        from lxml import etree
        root = etree.parse(str(file_path)).getroot()
    except Exception:
        return []
    notes = []
    for elem in root.iter():
        if not _is_zul_element(elem):
            continue
        tag = elem.tag.split('}')[-1]
        required = required_edition(tag)
        if (required is None or tag.lower() in own or tag.lower() in unavailable
                or EDITION_RANK[project] >= EDITION_RANK[required]):
            continue
        notes.append(f"Line {elem.sourceline}: <{tag}> requires ZK {required.upper()}; "
                     f"the project has {project.upper()} (from {build_name}).")
    return notes


def find_version_advisories(file_path: Path, major: int,
                            edition: tuple[str, str] | None) -> list[str]:
    """Layer 4's advisories, which report and never fail: edition and, before ZK 11, button variants."""
    notes = find_edition_mismatches(file_path, major, edition)
    if major < 11:
        notes += find_button_variants_before_zk11(file_path, major)
    return notes


def validate_version_compatibility(file_path: Path, major: int) -> tuple[bool, list[str]]:
    """
    Layer 4: Check for API incompatible with the target ZK major version.

    - Deprecated/removed attributes (all removed by ZK 8.x) are flagged for any
      supported target.
    - Components removed in ZK 10.x are flagged only for targets >= that version.
    - Attributes introduced in ZK 10.x are flagged for pre-10 targets, since
      they don't exist there.

    Returns:
        (True, []) if compatible
        (False, [error_messages]) if issues found
    """
    errors = []
    new_in_zk11 = components_added_in_zk11() if major < 11 else set()
    try:
        # Try to use lxml for line numbers if available
        try:
            from lxml import etree
            with open(file_path, 'rb') as f:
                root = etree.parse(f).getroot()
            use_lxml = True
        except ImportError:
            tree = ET.parse(file_path)
            root = tree.getroot()
            use_lxml = False
        
        # Check all elements
        for elem in root.iter():
            # Skip non-element nodes (comments, PIs) where tag is callable
            if not isinstance(elem.tag, str):
                continue
            # Get local name (without namespace)
            tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            tag_lower = tag.lower()
            
            line_str = f"Line {elem.sourceline}: " if use_lxml and hasattr(elem, 'sourceline') else ""

            # Check for removed components (only for targets at/above removal version)
            if tag_lower in REMOVED_COMPONENTS:
                removed_in, hint = REMOVED_COMPONENTS[tag_lower]
                if major >= removed_in:
                    errors.append(f"{line_str}Component <{tag}> is removed. {hint}")

            if tag_lower in new_in_zk11:
                errors.append(f"{line_str}Component {added_in_zk11_message(tag, major)}")

            # Check attributes
            for attr_name, attr_value in elem.attrib.items():
                attr_name_local = attr_name.split('}')[-1] if '}' in attr_name else attr_name

                # Removed/deprecated attributes (relevant to all supported targets)
                if attr_name_local in REMOVED_ATTRIBUTES:
                    components, hint = REMOVED_ATTRIBUTES[attr_name_local]
                    if tag_lower in components:
                        errors.append(f"{line_str}Attribute '{attr_name_local}' on <{tag}> is removed. {hint}")

                # ZK-10-only attributes used against a pre-10 target
                if major < 10 and attr_name_local in NEW_IN_ZK10_ATTRIBUTES:
                    components, hint = NEW_IN_ZK10_ATTRIBUTES[attr_name_local]
                    if tag_lower in components:
                        errors.append(f"{line_str}Attribute '{attr_name_local}' on <{tag}> is not available in ZK {major}. {hint}")

        return len(errors) == 0, errors

    except Exception as e:
        return False, [f"Compatibility check error: {e}"]
