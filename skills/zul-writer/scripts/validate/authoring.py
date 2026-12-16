"""Layer 5 (inline style advisory) and Layer 9 (authoring rules)."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .utility import DYNAMIC_CLASS_VALUE


# A style value that is computed while the page runs -- a colour or a width taken from a
# record -- cannot be expressed as a static class, so a binding or EL expression here is
# a legitimate inline style and not worth reporting.
DYNAMIC_STYLE_VALUE = re.compile(r'\$\{|@\s*(?:load|bind|init)\s*\(')


def find_inline_styles(file_path: Path) -> list[str]:
    """
    Layer 5 (advisory): report static style="..." attributes.

    A style attribute is rendered onto the widget's own element, so it outranks every
    rule any stylesheet can write: the page stops being themeable, later CSS silently
    loses to it, and no :hover/:focus/@media rule can reach it. The same declarations
    pasted onto several components then drift apart, where one class would be edited
    once. The fix is always the same -- move the declarations into the page's <style>
    block as a class and attach it with sclass.

    This is a convention rather than a correctness question, and a page may have a
    defensible one-off, so this layer reports and never fails the run.
    """
    notes = []
    try:
        try:
            from lxml import etree
            with open(file_path, 'rb') as f:
                root = etree.parse(f).getroot()
            use_lxml = True
        except ImportError:
            root = ET.parse(file_path).getroot()
            use_lxml = False

        for elem in root.iter():
            if not isinstance(elem.tag, str):
                continue
            tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            for attr_name, attr_value in elem.attrib.items():
                local = attr_name.split('}')[-1] if '}' in attr_name else attr_name
                if local != "style" or DYNAMIC_STYLE_VALUE.search(attr_value or ""):
                    continue
                line_str = f"Line {elem.sourceline}: " if use_lxml and hasattr(elem, 'sourceline') else ""
                value = " ".join((attr_value or "").split())
                if len(value) > 60:
                    value = value[:57] + "..."
                notes.append(f'{line_str}<{tag} style="{value}">')
        return notes

    except Exception:
        # Never let the advisory layer speak up about anything but inline styles: the
        # failing layers above have already reported whatever made parsing impossible.
        return []


# --- Layer 9: authoring rules ------------------------------------------------
# Rules SKILL.md used to state as prose and that the markup alone decides. Each
# finding names the fix, because the message is the only guidance an agent that
# skipped the prose will ever read.

NATIVE_NAMESPACES = ("native", "http://www.zkoss.org/2005/zk/native", "xhtml",
                     "http://www.w3.org/1999/xhtml")
BINDING_VALUE = re.compile(
    r'^\s*@\s*(load|bind|save|init|command|global-command|ref|template|validator|converter)\s*\(')
ID_SPACE_OWNERS = {"window", "idspace"}
# A component whose rows come from `model` discards literal rows written beside it
# (doc/zk-measured-behaviour.md §2). Only the three families measured are listed.
LITERAL_ROW_PATHS = {"listbox": [("listitem",)], "grid": [("rows", "row")],
                     "tree": [("treechildren", "treeitem")]}
NATIVE_REPLACEMENTS = {"table": "<grid> or <listbox>", "select": "<combobox>, <listbox mold=\"select\"> or <selectbox>"}
CONDITIONAL_ATTRS = ("if", "unless", "forEach")
# <include src> is judged only when it names a page file by a literal path: anything with an
# EL, a binding, a ~ prefix, a scheme or a locale wildcard is resolved at run time, and a
# path without a page extension may be a servlet (zkbooks: src="/sales-report?region=X").
INCLUDE_PAGE_SUFFIXES = (".zul", ".zhtml", ".html", ".htm", ".jsp", ".xhtml")
INCLUDE_DYNAMIC = re.compile(r'\$\{|@|~|://|\*')


def _split_tag(tag: str) -> tuple[str, str]:
    if '}' in tag:
        ns, local = tag[1:].split('}', 1)
        return ns, local
    return "", tag


def _local_attrs(elem) -> dict:
    return {k.split('}')[-1]: v for k, v in elem.attrib.items()}


def _is_mvvm_scope(attrs: dict) -> bool:
    # A dynamic apply="${ctrl}" may well be a BindComposer subclass: it cannot be told
    # from the markup, so it counts as a binder rather than risk a false advisory.
    apply = attrs.get("apply") or ""
    return "viewModel" in attrs or "BindComposer" in apply or bool(DYNAMIC_CLASS_VALUE.search(apply))


def _web_root(file_path: Path) -> Path | None:
    """The directory an absolute include path is resolved against: the nearest ancestor
    that holds WEB-INF or is a Maven/Gradle `webapp` folder. None when neither exists,
    because then the file's place in the application is unknown."""
    for parent in file_path.resolve().parents:
        if (parent / "WEB-INF").is_dir() or parent.name == "webapp":
            return parent
    return None


def _missing_include_target(file_path: Path, src: str) -> Path | None:
    """The file an <include src> names when it can be resolved and does not exist."""
    src = src.strip()
    if not src or INCLUDE_DYNAMIC.search(src):
        return None
    path = src.split('?', 1)[0].split('#', 1)[0]
    if not path.lower().endswith(INCLUDE_PAGE_SUFFIXES):
        return None
    if path.startswith('/'):
        root = _web_root(file_path)
        if root is None:
            return None
        target = root / path.lstrip('/')
    else:
        target = file_path.resolve().parent / path
    return None if target.exists() else target


def check_authoring_rules(file_path: Path) -> tuple[list[str], list[str]]:
    """
    Layer 9: rules about how the page is written that the markup alone decides.

    Returns (errors, advisories). Errors are markup that is certain to break:
      - z-icon-* on <label>: .z-label's own font-family outranks the icon font, so the
        glyph draws as an empty box (doc/zk-measured-behaviour.md §1)
      - an id declared twice in one ID space: UiException "Not unique in ID space"
        while the page is composed (measured on 11.0.0-Beta-Eval)
      - literal rows beside a `model` on listbox/grid/tree: setting the model discards
        them, so they are markup that displays nothing. MVC's setModel() lives in Java
        and is invisible here; preview-zul.py's literal-rows-discarded covers that (D18)
      - <include src="..."> naming a page file that does not exist: the include shows an
        error instead of the page (debug eval C7)
    Advisories are conventions or cases a parent page can legitimately change:
      - a binding with no viewModel above it (evaluates to nothing, silently -- unless
        the file is <include>d into a page that has one)
      - viewModel and a non-binder apply composer on one page (two patterns)
      - <?style ?>, more than one <style> element
      - <n:table>/<n:select> where a ZK component exists
      - <template var="..."> outside MVVM, where var is ignored and the variable is `each`
      - a component with a model and templates, none named `model` (or model:*) and no
        @template(...) choosing one: the default renderer prints toString (debug eval C4).
        Java may set a renderer of its own, so this stays advisory
      - hflex="<n>" on a child of hflex="min": the parent sizes to its children's own
        widths, so the child gets no room to grow (debug eval C8, measured 633px of 834px)
    """
    errors: list[str] = []
    advisories: list[str] = []
    try:
        try:
            from lxml import etree
            with open(file_path, 'rb') as f:
                root = etree.parse(f).getroot()
        except ImportError:
            root = ET.parse(file_path).getroot()
    except Exception:
        return [], []  # Layer 1 has already reported why the file does not parse

    def where(elem) -> str:
        line = getattr(elem, "sourceline", None)
        return f"Line {line}: " if line else ""

    def locate(tag: str, attrs: dict) -> str:
        return f'{tag}#{attrs["id"]}' if attrs.get("id") else f"<{tag}>"

    unbound_bindings: list[str] = []
    template_vars: list[str] = []
    has_controller = False
    style_elements = 0
    has_view_model = False
    plain_composers: list[str] = []
    id_spaces: dict[int, dict[str, int]] = {}

    def walk(elem, space_key: int, mvvm: bool, conditional: bool, in_template: bool):
        nonlocal style_elements, has_view_model, has_controller
        if not isinstance(elem.tag, str):
            return
        ns, tag = _split_tag(elem.tag)
        native = ns in NATIVE_NAMESPACES
        attrs = _local_attrs(elem)
        mvvm = mvvm or _is_mvvm_scope(attrs)
        if "viewModel" in attrs:
            has_view_model = True
        if "viewModel" in attrs or "apply" in attrs:
            has_controller = True
        apply = attrs.get("apply")
        if apply and "BindComposer" not in apply and not DYNAMIC_CLASS_VALUE.search(apply):
            plain_composers.append(f"{where(elem)}apply=\"{apply}\"")
        conditional = conditional or any(a in attrs for a in CONDITIONAL_ATTRS)

        if not native:
            # R1: icon class on <label>
            if tag == "label":
                for token in (attrs.get("sclass") or "").split():
                    if token.startswith("z-icon-"):
                        errors.append(
                            f'{where(elem)}{locate(tag, attrs)} sclass="{token}": an icon class on '
                            f'<label> draws an empty box -- .z-label\'s font-family outranks the icon '
                            f'font. Put it on a <span>/<div>, or on iconSclass of a button/menuitem.')
            # R4: count <style> elements
            if tag == "style":
                style_elements += 1
            # R8: literal rows beside a model
            if attrs.get("model", "").strip() and tag in LITERAL_ROW_PATHS:
                for path in LITERAL_ROW_PATHS[tag]:
                    level = [elem]
                    for step in path:
                        level = [c for p in level for c in p
                                 if isinstance(c.tag, str) and _split_tag(c.tag)[1] == step]
                    if level:
                        errors.append(
                            f'{where(elem)}{locate(tag, attrs)} has model="{attrs["model"]}" and '
                            f'{len(level)} literal <{path[-1]}> -- setting a model discards them, so '
                            f'they never display. Delete the literal rows; render the items with a '
                            f'<template name="model"> instead.')
            # R9: include of a page file that does not exist
            if tag == "include":
                missing = _missing_include_target(file_path, attrs.get("src") or "")
                if missing is not None:
                    errors.append(
                        f'{where(elem)}<include src="{attrs["src"]}">: {missing} does not exist, so '
                        f'the include shows an error instead of the page. Fix the path (relative to '
                        f'this file, or to the web root when it starts with /).')
            # R10: templates beside a model, none of which the model will use
            model_attr = attrs.get("model", "")
            if model_attr.strip() and "@template" not in model_attr.replace(" ", ""):
                names = [_local_attrs(c).get("name", "") for c in elem
                         if isinstance(c.tag, str) and _split_tag(c.tag)[1] == "template"]
                if names and not any(n == "model" or n.startswith("model:") for n in names):
                    advisories.append(
                        f'{where(elem)}{locate(tag, attrs)} has a model and <template name='
                        f'"{names[0]}">, but no template named "model": the default renderer prints '
                        f'each item\'s toString(). Rename it to name="model", or pick it with '
                        f'@template(\'{names[0]}\') in the model binding.')
            # R11: a flexible child inside a parent that sizes to its children
            parent = elem.getparent() if hasattr(elem, "getparent") else None
            child_flex = (attrs.get("hflex") or "").strip()
            if (parent is not None and isinstance(parent.tag, str)
                    and (_local_attrs(parent).get("hflex") or "").strip() == "min"
                    and re.fullmatch(r'[1-9]\d*|true', child_flex)):
                advisories.append(
                    f'{where(elem)}{locate(tag, attrs)} hflex="{child_flex}" inside '
                    f'<{_split_tag(parent.tag)[1]} hflex="min">: the parent sizes to its children\'s '
                    f'own widths, so this child gets no room to grow. Give the parent a width or '
                    f'hflex="1", or give the child a fixed width.')
            # R6: template var outside MVVM
            if tag == "template" and attrs.get("var") and not mvvm and not in_template:
                template_vars.append(
                    f'{where(elem)}<template var="{attrs["var"]}"> outside a viewModel: without a '
                    f'binder var is ignored and the variable is always `each` -- write ${{each...}}.')
        else:
            # R5: native element where a ZK component exists
            if tag in NATIVE_REPLACEMENTS:
                advisories.append(
                    f'{where(elem)}native <{tag}>: use {NATIVE_REPLACEMENTS[tag]} -- the ZK '
                    f'component brings selection, sorting, paging and theming.')

        # R3: a binding with no viewModel in scope. Inside a <template> the scope is
        # wherever the template is applied, which the file does not have to show.
        if not mvvm and not in_template:
            for name, value in attrs.items():
                if BINDING_VALUE.match(value or ""):
                    unbound_bindings.append(f'{where(elem)}<{tag} {name}="{value.strip()}">')

        # R2: duplicate id within one ID space
        elem_id = attrs.get("id")
        if (elem_id and not conditional and not in_template
                and not DYNAMIC_CLASS_VALUE.search(elem_id)):
            seen = id_spaces.setdefault(space_key, {})
            if elem_id in seen:
                errors.append(
                    f'{where(elem)}id="{elem_id}" is already used at line {seen[elem_id]} in the '
                    f'same ID space -- the page fails with "Not unique in ID space". Rename one, '
                    f'or wrap one part in <idspace>/<window>.')
            else:
                seen[elem_id] = getattr(elem, "sourceline", 0) or 0

        child_space = id(elem) if (not native and tag in ID_SPACE_OWNERS) else space_key
        child_template = in_template or (not native and tag == "template")
        for child in elem:
            walk(child, child_space, mvvm, conditional, child_template)

    walk(root, id(root), False, False, False)

    # A file that declares no controller at all is a fragment as far as the markup can
    # tell (an <include>d part, a snippet): its bindings belong to whoever includes it.
    if not has_controller:
        unbound_bindings.clear()
        template_vars.clear()
    advisories.extend(template_vars)
    if unbound_bindings:
        shown = unbound_bindings[:3]
        more = len(unbound_bindings) - len(shown)
        advisories.append(
            f'{len(unbound_bindings)} binding expression(s) with no viewModel above them evaluate '
            f'to nothing, silently. Move them inside the component that carries viewModel, or add '
            f'viewModel="@id(\'vm\') @init(...)" on an ancestor.')
        advisories.extend(f"  {s}" for s in shown)
        if more:
            advisories.append(f"  ... and {more} more")
    if has_view_model and plain_composers:
        advisories.append(
            f'viewModel and a Composer on one page: {", ".join(plain_composers)}. Write one pattern '
            f'per page -- move the Composer\'s behaviour into the ViewModel, or drop the viewModel.')
    if style_elements > 1:
        advisories.append(f'{style_elements} <style> elements: keep the page\'s CSS in one, near the top.')
    try:
        raw = file_path.read_text(encoding="utf-8")
        raw = re.sub(r'<!--.*?-->', '', raw, flags=re.S)
        if re.search(r'<\?style\b', raw):
            advisories.append('<?style ?> processing instruction: put the CSS in a <style> element '
                              'and attach it with sclass instead.')
    except OSError:
        pass
    return errors, advisories
