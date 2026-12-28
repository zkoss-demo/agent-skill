"""Layer 5 (inline style advisory) and Layer 9 (authoring rules)."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from pathlib import Path

from .utility import DYNAMIC_CLASS_VALUE


# A style value that is computed while the page runs -- a colour or a width taken from a
# record -- cannot be expressed as a static class, so a binding or EL expression here is
# a legitimate inline style and not worth reporting.
DYNAMIC_STYLE_VALUE = re.compile(r'\$\{|@\s*(?:load|bind|init)\s*\(')

# `@\s*command` cannot match @global-command, whose own placement is not judged here.
COMMAND_BINDING = re.compile(r'@\s*command\s*\(')
# The event that fires when the user changes each value attribute, for the fix hint.
# Both annotations whose arguments after the command name must be written key=value.
COMMAND_ANNOTATION = re.compile(r'@\s*(command|global-command)\s*\(')
KEYED_ARGUMENT = re.compile(r'\s*([\w$.-]+)\s*=(?!=)')
OPENERS, CLOSERS = "([{", ")]}"
# Inputs whose value is not text; onChange hands their InputEvent the raw text the user typed.
# A textbox or combobox is absent: its value is that text.
TYPED_INPUTS = {"intbox", "longbox", "doublebox", "decimalbox", "spinner", "doublespinner",
                "datebox", "timebox"}
INPUT_EVENTS = {"onChange", "onChanging"}
EVENT_VALUE = re.compile(r'\bevent\.value\b')
VALUE_EVENTS = {"selectedItem": "onSelect", "selectedIndex": "onSelect", "selectedItems": "onSelect",
                "value": "onChange", "checked": "onCheck", "open": "onOpen"}


def declares_only_class_inputs(style: str, class_tokens: list[str],
                               utility_inputs: dict[str, set[str]]) -> bool:
    """True when every declaration in `style` sets a custom property that one of the
    element's utility classes lists in its manifest `inputs` -- the one inline style a
    class cannot replace, because the value is the page's own (style="--zk-cols: 3")."""
    accepted = set().union(*(utility_inputs.get(token, set()) for token in class_tokens))
    properties = [declaration.split(":", 1)[0].strip()
                  for declaration in style.split(";") if declaration.strip()]
    return bool(properties) and all(name in accepted for name in properties)


def find_inline_styles(file_path: Path, utility_inputs: dict[str, set[str]] | None = None) -> list[str]:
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

    `utility_inputs` (ZK 11+, see load_utility_inputs) exempts a style that only sets the
    custom properties a utility class on the same element takes as input.
    """
    utility_inputs = utility_inputs or {}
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
                class_tokens = (elem.get("sclass") or elem.get("class") or "").split()
                if declares_only_class_inputs(attr_value or "", class_tokens, utility_inputs):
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


@dataclass
class _Findings:
    """What one pass over the page collects: the findings plus the facts the closing
    rules of check_authoring_rules need (whether a viewModel or controller exists)."""
    file_path: Path
    errors: list[str] = field(default_factory=list)
    advisories: list[str] = field(default_factory=list)
    unbound_bindings: list[str] = field(default_factory=list)
    template_vars: list[str] = field(default_factory=list)
    plain_composers: list[str] = field(default_factory=list)
    id_spaces: dict[int, dict[str, int]] = field(default_factory=dict)
    style_elements: int = 0
    has_view_model: bool = False
    has_controller: bool = False


@dataclass(frozen=True)
class _Scope:
    """What an element inherits from its ancestors."""
    space_key: int
    mvvm: bool = False
    conditional: bool = False
    in_template: bool = False


def _where(elem) -> str:
    line = getattr(elem, "sourceline", None)
    return f"Line {line}: " if line else ""


def _locate(tag: str, attrs: dict) -> str:
    return f'{tag}#{attrs["id"]}' if attrs.get("id") else f"<{tag}>"


def _record_controller_facts(findings: _Findings, elem, attrs: dict) -> None:
    if "viewModel" in attrs:
        findings.has_view_model = True
    if "viewModel" in attrs or "apply" in attrs:
        findings.has_controller = True
    apply = attrs.get("apply")
    if apply and "BindComposer" not in apply and not DYNAMIC_CLASS_VALUE.search(apply):
        findings.plain_composers.append(f"{_where(elem)}apply=\"{apply}\"")


def _check_icon_class_on_label(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    if tag != "label":
        return
    for token in (attrs.get("sclass") or "").split():
        if token.startswith("z-icon-"):
            findings.errors.append(
                f'{_where(elem)}{_locate(tag, attrs)} sclass="{token}": an icon class on '
                f'<label> draws an empty box -- .z-label\'s font-family outranks the icon '
                f'font. Put it on a <span>/<div>, or on iconSclass of a button/menuitem.')


def _count_style_element(findings: _Findings, tag: str) -> None:
    if tag == "style":
        findings.style_elements += 1


def _check_literal_rows_beside_model(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    if not (attrs.get("model", "").strip() and tag in LITERAL_ROW_PATHS):
        return
    for path in LITERAL_ROW_PATHS[tag]:
        level = [elem]
        for step in path:
            level = [c for p in level for c in p
                     if isinstance(c.tag, str) and _split_tag(c.tag)[1] == step]
        if level:
            findings.errors.append(
                f'{_where(elem)}{_locate(tag, attrs)} has model="{attrs["model"]}" and '
                f'{len(level)} literal <{path[-1]}> -- setting a model discards them, so '
                f'they never display. Delete the literal rows; render the items with a '
                f'<template name="model"> instead.')


def _check_include_target(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    if tag != "include":
        return
    missing = _missing_include_target(findings.file_path, attrs.get("src") or "")
    if missing is not None:
        findings.errors.append(
            f'{_where(elem)}<include src="{attrs["src"]}">: {missing} does not exist, so '
            f'the include shows an error instead of the page. Fix the path (relative to '
            f'this file, or to the web root when it starts with /).')


def _check_unused_templates(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    model_attr = attrs.get("model", "")
    if not model_attr.strip() or "@template" in model_attr.replace(" ", ""):
        return
    names = [_local_attrs(c).get("name", "") for c in elem
             if isinstance(c.tag, str) and _split_tag(c.tag)[1] == "template"]
    if names and not any(n == "model" or n.startswith("model:") for n in names):
        findings.advisories.append(
            f'{_where(elem)}{_locate(tag, attrs)} has a model and <template name='
            f'"{names[0]}">, but no template named "model": the default renderer prints '
            f'each item\'s toString(). Rename it to name="model", or pick it with '
            f'@template(\'{names[0]}\') in the model binding.')


def _check_flexible_child_of_min_parent(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    parent = elem.getparent() if hasattr(elem, "getparent") else None
    child_flex = (attrs.get("hflex") or "").strip()
    if (parent is not None and isinstance(parent.tag, str)
            and (_local_attrs(parent).get("hflex") or "").strip() == "min"
            and re.fullmatch(r'[1-9]\d*|true', child_flex)):
        findings.advisories.append(
            f'{_where(elem)}{_locate(tag, attrs)} hflex="{child_flex}" inside '
            f'<{_split_tag(parent.tag)[1]} hflex="min">: the parent sizes to its children\'s '
            f'own widths, so this child gets no room to grow. Give the parent a width or '
            f'hflex="1", or give the child a fixed width.')


def _check_charts_width(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    if tag == "charts" and attrs.get("width"):
        findings.advisories.append(
            f'{_where(elem)}<charts> width="{attrs["width"]}": a chart is 100% wide by default '
            f'and fills its parent. Drop width and size the parent instead.')


EACH_PROPERTY = re.compile(r'\$\{[^}]*?\beach\.(\w+)')


def _check_mvc_tree_template_each(findings: _Findings, elem, tag: str, scope: _Scope) -> None:
    # Outside a binder a tree template's `each` is the TreeNode, so the item is one hop
    # further in: ${each.data.name}. ${each.name} renders blank or throws "Property 'name'
    # not found on type DefaultTreeNode". A grid/listbox template's each IS the item.
    if tag != "tree" or scope.mvvm:
        return
    for template in elem:
        if not (isinstance(template.tag, str) and _split_tag(template.tag)[1] == "template"):
            continue
        for node in template.iter():
            if not isinstance(node.tag, str):
                continue
            for value in node.attrib.values():
                for prop in EACH_PROPERTY.findall(value or ""):
                    if prop != "data":
                        findings.advisories.append(
                            f'{_where(node)}${{each.{prop}...}} in a <tree> template outside '
                            f'a viewModel: each is the TreeNode here, so write '
                            f'${{each.data.{prop}}}.')
                        return


def _check_template_var_outside_mvvm(findings: _Findings, elem, tag: str, attrs: dict,
                                     scope: _Scope) -> None:
    if tag == "template" and attrs.get("var") and not scope.mvvm and not scope.in_template:
        findings.template_vars.append(
            f'{_where(elem)}<template var="{attrs["var"]}"> outside a viewModel: without a '
            f'binder var is ignored and the variable is always `each` -- write ${{each...}}.')


def _check_native_replacement(findings: _Findings, elem, tag: str) -> None:
    if tag in NATIVE_REPLACEMENTS:
        findings.advisories.append(
            f'{_where(elem)}native <{tag}>: use {NATIVE_REPLACEMENTS[tag]} -- the ZK '
            f'component brings selection, sorting, paging and theming.')


def _check_command_on_value_attribute(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    for name, value in attrs.items():
        if not name.startswith("on") and COMMAND_BINDING.search(value or ""):
            findings.errors.append(
                f'{_where(elem)}<{tag} {name}="{value.strip()}">: @command only runs from an event '
                f'attribute; on {name} it never runs and nothing reports it. Move it to the event: '
                f'{name}="@bind(...)" {VALUE_EVENTS.get(name, "on<Event>")}="@command(...)".')


def _annotation_arguments(value: str, start: int) -> list[str]:
    """The top-level, comma-separated arguments of the annotation whose `(` ends at `start`.
    Quotes and brackets are tracked so a comma inside 'a, b' or f(x, y) does not split."""
    arguments, current, depth, quote = [], [], 0, None
    index = start
    while index < len(value):
        char = value[index]
        index += 1
        if quote:
            current.append(char)
            if char == "\\" and index < len(value):
                current.append(value[index])
                index += 1
            elif char == quote:
                quote = None
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char in OPENERS:
            depth += 1
            current.append(char)
        elif char in CLOSERS and depth == 0:
            break
        elif char in CLOSERS:
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            arguments.append("".join(current))
            current = []
        else:
            current.append(char)
    arguments.append("".join(current))
    return arguments


def _check_command_arguments(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    # ZK's annotation parser keeps only the LAST unnamed argument. So a second unnamed
    # argument silently replaces the command name (measured on ZK 9.6, 10.1, 11), and an
    # unnamed argument beside a key called `value` is concatenated with it and rejected when
    # the page loads ("only allow one string of @command").
    for name, value in attrs.items():
        for annotation in COMMAND_ANNOTATION.finditer(value or ""):
            arguments = _annotation_arguments(value, annotation.end())
            unnamed = [a.strip() for a in arguments if not KEYED_ARGUMENT.match(a)]
            keys = [KEYED_ARGUMENT.match(a).group(1) for a in arguments if KEYED_ARGUMENT.match(a)]
            where = f'{_where(elem)}<{tag} {name}="{value.strip()}">'
            if len(unnamed) > 1:
                findings.errors.append(
                    f'{where}: {len(unnamed)} unnamed arguments, and only the last one is kept -- '
                    f'the command name is lost and `{unnamed[-1]}` becomes the name. Give every '
                    f'argument after the name a key: @{annotation.group(1)}(\'name\', '
                    f'key={unnamed[1]}).')
            if unnamed and "value" in keys:
                findings.errors.append(
                    f'{where}: `value` is the annotation\'s default key, so it collides with the '
                    f'command name and the binder rejects the page at load. Rename the key.')


def _check_raw_event_value_on_typed_input(findings: _Findings, elem, tag: str, attrs: dict) -> None:
    if tag not in TYPED_INPUTS:
        return
    for name in INPUT_EVENTS & attrs.keys():
        value = attrs[name] or ""
        for annotation in COMMAND_ANNOTATION.finditer(value):
            arguments = _annotation_arguments(value, annotation.end())
            if any(EVENT_VALUE.search(argument) for argument in arguments[1:]):
                findings.advisories.append(
                    f'{_where(elem)}<{tag} {name}="{value.strip()}">: event.value arrives as the '
                    f'raw text (e.g. "4"), not the converted value. Pass self.value, or bind the '
                    f'property with value="@bind(...)".')


def _collect_unbound_bindings(findings: _Findings, elem, tag: str, attrs: dict,
                              scope: _Scope) -> None:
    # Inside a <template> the scope is wherever the template is applied, which the file
    # does not have to show.
    if scope.mvvm or scope.in_template:
        return
    for name, value in attrs.items():
        if BINDING_VALUE.match(value or ""):
            findings.unbound_bindings.append(f'{_where(elem)}<{tag} {name}="{value.strip()}">')


def _check_duplicate_id(findings: _Findings, elem, attrs: dict, scope: _Scope) -> None:
    elem_id = attrs.get("id")
    if (not elem_id or scope.conditional or scope.in_template
            or DYNAMIC_CLASS_VALUE.search(elem_id)):
        return
    seen = findings.id_spaces.setdefault(scope.space_key, {})
    if elem_id in seen:
        findings.errors.append(
            f'{_where(elem)}id="{elem_id}" is already used at line {seen[elem_id]} in the '
            f'same ID space -- the page fails with "Not unique in ID space". Rename one, '
            f'or wrap one part in <idspace>/<window>.')
    else:
        seen[elem_id] = getattr(elem, "sourceline", 0) or 0


def _walk(elem, findings: _Findings, scope: _Scope) -> None:
    if not isinstance(elem.tag, str):
        return
    ns, tag = _split_tag(elem.tag)
    native = ns in NATIVE_NAMESPACES
    attrs = _local_attrs(elem)
    scope = replace(scope, mvvm=scope.mvvm or _is_mvvm_scope(attrs),
                    conditional=scope.conditional or any(a in attrs for a in CONDITIONAL_ATTRS))
    _record_controller_facts(findings, elem, attrs)

    if native:
        _check_native_replacement(findings, elem, tag)
    else:
        _check_icon_class_on_label(findings, elem, tag, attrs)
        _count_style_element(findings, tag)
        _check_literal_rows_beside_model(findings, elem, tag, attrs)
        _check_include_target(findings, elem, tag, attrs)
        _check_unused_templates(findings, elem, tag, attrs)
        _check_flexible_child_of_min_parent(findings, elem, tag, attrs)
        _check_template_var_outside_mvvm(findings, elem, tag, attrs, scope)
        _check_charts_width(findings, elem, tag, attrs)
        _check_mvc_tree_template_each(findings, elem, tag, scope)
    _check_command_on_value_attribute(findings, elem, tag, attrs)
    _check_command_arguments(findings, elem, tag, attrs)
    if not native:
        _check_raw_event_value_on_typed_input(findings, elem, tag, attrs)
    _collect_unbound_bindings(findings, elem, tag, attrs, scope)
    _check_duplicate_id(findings, elem, attrs, scope)

    child_scope = replace(
        scope,
        space_key=id(elem) if (not native and tag in ID_SPACE_OWNERS) else scope.space_key,
        in_template=scope.in_template or (not native and tag == "template"))
    for child in elem:
        _walk(child, findings, child_scope)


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
      - @command(...) in an attribute that is not an event (selectedItem="@bind(x)
        @command('y')"): the command never runs and nothing reports it (A/B pilot 2, S1 A)
      - @command / @global-command with two unnamed arguments (the command name is silently
        lost), or an unnamed argument beside a key called `value` (rejected at page load)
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
      - event.value in the @command/@global-command arguments of onChange/onChanging on a
        typed input (intbox, datebox, ...): it is the raw text, not the converted value
      - hflex="<n>" on a child of hflex="min": the parent sizes to its children's own
        widths, so the child gets no room to grow (debug eval C8, measured 633px of 834px)
    """
    try:
        try:
            from lxml import etree
            with open(file_path, 'rb') as f:
                root = etree.parse(f).getroot()
        except ImportError:
            root = ET.parse(file_path).getroot()
    except Exception:
        return [], []  # Layer 1 has already reported why the file does not parse

    findings = _Findings(file_path)
    _walk(root, findings, _Scope(id(root)))
    errors, advisories = findings.errors, findings.advisories
    unbound_bindings, template_vars = findings.unbound_bindings, findings.template_vars
    plain_composers, style_elements = findings.plain_composers, findings.style_elements
    has_view_model, has_controller = findings.has_view_model, findings.has_controller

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
