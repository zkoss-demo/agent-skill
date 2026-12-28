"""Layer 7: controller cross-check."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path


# --- Layer 7: controller cross-check --------------------------------------
# @Wire binds a Java field to a ZUL id. A wrong type compiles, validates, renders
# fine, and leaves the field null: ZK's Selectors.injectComponent skips a matched
# component that is not an instance of the field type and injects null, so the
# first use throws NullPointerException. A wrong id leaves the field null too. Neither the validator nor the render can see either one,
# which is what puts this in reach of a source check and nothing else.

# Families where one element-named class inherits from another, so a field typed as
# the ancestor is perfectly legal. The rule cannot tell those apart without a real
# class hierarchy, so it declines to judge any component in this set. Skipping a
# whole family is a deliberate trade: a missed defect costs a round, a false
# accusation costs the agent's trust in the whole list.
WIRE_AMBIGUOUS_FAMILIES = {
    # Textbox is the ancestor of combobox and bandbox, but not of the numeric boxes.
    "textbox", "combobox", "bandbox", "intbox", "longbox", "doublebox", "decimalbox",
    "spinner", "doublespinner", "datebox", "timebox",
    # Radio extends Checkbox.
    "checkbox", "radio",
    # Hbox and Vbox extend Box.
    "box", "hbox", "vbox",
    # Group and Groupfoot extend Row; Listgroup and Listgroupfoot extend Listitem.
    "row", "group", "groupfoot", "listitem", "listgroup", "listgroupfoot",
    # Combobutton extends Button.
    "button", "combobutton",
}

# An id may legitimately come from somewhere this file cannot see.
WIRE_OPAQUE_TAGS = {"include", "foreach", "apply", "if", "choose", "when", "otherwise"}

# @Wire, then optionally ("selector"), then a field declaration. Methods are excluded
# by requiring the declaration to end in a semicolon.
WIRE_FIELD = re.compile(
    r'@Wire\s*(?:\(\s*"([^"]*)"\s*\)\s*)?'
    r'(?:(?:private|protected|public|static|final|transient|volatile)\s+)*'
    r'([A-Za-z_][\w.]*)\s+([A-Za-z_]\w*)\s*(?:=[^;]*)?;'
)
WIRE_LISTEN = re.compile(r'@Listen\s*\(\s*"([^"]*)"\s*\)')


def _top_level_body_span(source: str) -> tuple[int, int] | None:
    """
    The character range of the outermost type's body, exclusive of its braces.

    Why this is needed: a composer may declare a nested class that is itself a
    component -- `public class ArticleEditor extends Window` inside the composer,
    building its own UI. Its @Wire fields are wired against that component's own
    tree, so measuring them against this ZUL accuses correct code. Measured on ZK's
    own documentation: 2 false accusations out of 170 real fields, all of this shape.

    `source` must already have comments and string literals blanked in place, so a
    brace inside either cannot be counted and every offset is still true.
    """
    opener = re.search(r'\b(?:class|interface|enum|record)\b[^{;]*\{', source)
    if opener is None:
        return None
    start = opener.end()
    depth = 1
    for i in range(start, len(source)):
        ch = source[i]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return start, i
    return start, len(source)


def _blank_literals(source: str) -> str:
    """Replace string and char literal contents with spaces, preserving length so
    every offset computed against the result is still an offset into the original."""
    def blank(match):
        return match.group(0)[0] + ' ' * (len(match.group(0)) - 2) + match.group(0)[-1]
    source = re.sub(r'"(?:\\.|[^"\\\n])*"', blank, source)
    return re.sub(r"'(?:\\.|[^'\\\n])*'", blank, source)


def _tag_to_class(tag: str) -> str:
    """ZK's ZUL tags map to class names by capitalising the first letter, with no
    other transformation: a -> A, hlayout -> Hlayout, toolbarbutton -> Toolbarbutton."""
    return tag[:1].upper() + tag[1:]


def validate_controller_wiring(zul_path: Path, controller_path: Path,
                               element_names: set[str]) -> tuple[bool, list[str]]:
    """
    Layer 7: cross-check @Wire fields in a controller against the ZUL's ids.

    Reports three things it can establish from the two files alone:
      - a wired id that no component in the ZUL declares (the field stays null)
      - a field whose type is a different concrete component than the one it names
      - a @Listen #id selector that no component declares (the handler never fires)

    Everything it cannot establish, it stays silent about: see WIRE_AMBIGUOUS_FAMILIES
    and WIRE_OPAQUE_TAGS.
    """
    errors = []
    try:
        try:
            from lxml import etree
            with open(zul_path, 'rb') as f:
                root = etree.parse(f).getroot()
        except ImportError:
            root = ET.parse(zul_path).getroot()

        id_to_tag = {}
        opaque = False
        for elem in root.iter():
            if not isinstance(elem.tag, str):
                continue
            tag = (elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag)
            if tag.lower() in WIRE_OPAQUE_TAGS:
                opaque = True
            for name, value in elem.attrib.items():
                if (name.split('}')[-1] if '}' in name else name) == 'id':
                    id_to_tag[value] = tag

        source = controller_path.read_text(encoding='utf-8', errors='replace')
        # Blank comments rather than removing them, so a commented-out @Wire is not
        # read as real AND every remaining match keeps its true offset. Deleting them
        # shifts every line number after the first comment, which sends the reader to
        # the wrong line -- a wrong location is worse than no location.
        blank = lambda m: re.sub(r'[^\n]', ' ', m.group(0))
        source = re.sub(r'/\*.*?\*/', blank, source, flags=re.S)
        source = re.sub(r'//[^\n]*', blank, source)

        # Braces are counted on a copy with literals blanked too, because a brace
        # inside "{0}" would shift the depth. Matching still uses `source`, where
        # the @Wire("#id") selector is intact -- blanking preserves length, so the
        # two strings share every offset.
        body = _top_level_body_span(_blank_literals(source))
        nesting = _blank_literals(source)

        def in_top_level_class(pos: int) -> bool:
            # Only the outermost class is wired against this ZUL. A member of a nested
            # class belongs to that class's own component tree, so nothing true can be
            # said about it here.
            if body is None:
                return True
            start, end = body
            return start <= pos < end and nesting.count('{', start, pos) == nesting.count('}', start, pos)

        for match in WIRE_FIELD.finditer(source):
            selector, field_type, field_name = match.groups()
            # Anchor on the token that has to change: the type for a type mismatch, the
            # selector (or the field name it defaults to) for an id nothing declares. The
            # annotation is usually on the line above the type, so the two differ.
            line = source.count('\n', 0, match.start(2)) + 1
            id_line = source.count('\n', 0, match.start(1) if selector is not None
                                   else match.start(3)) + 1

            # Generics and arrays are collections of components, not one component.
            if '<' in field_type or '[' in field_type:
                continue

            if not in_top_level_class(match.start(2)):
                continue

            if selector is None:
                target_id = field_name
            elif re.fullmatch(r'#[A-Za-z_][\w-]*', selector.strip()):
                target_id = selector.strip()[1:]
            else:
                # A class or pseudo-class selector can match many components.
                continue

            simple_type = field_type.rsplit('.', 1)[-1]
            zul_tag = id_to_tag.get(target_id)

            if zul_tag is None:
                if opaque:
                    # An <include> or a shadow element can contribute ids this file
                    # never shows, so absence proves nothing here.
                    continue
                errors.append(
                    f"Line {id_line}: @Wire {simple_type} {field_name} names id '{target_id}', which "
                    f"no component in {zul_path.name} declares. The field stays null and the first "
                    f"use throws NullPointerException."
                )
                continue

            # Only compare when both sides are unambiguously concrete components.
            if simple_type.lower() not in element_names:
                continue
            if zul_tag.lower() in WIRE_AMBIGUOUS_FAMILIES or simple_type.lower() in WIRE_AMBIGUOUS_FAMILIES:
                continue

            expected = _tag_to_class(zul_tag)
            if simple_type != expected:
                article = "an" if expected[:1] in "AEIOU" else "a"
                errors.append(
                    f"Line {line}: @Wire {simple_type} {field_name} is wired to <{zul_tag} "
                    f"id=\"{target_id}\">, which is {article} {expected}. This compiles and renders, "
                    f"but ZK skips a component of the wrong type and leaves the field null, so its "
                    f"first use throws NullPointerException. Change the field type to {expected}."
                )

        # @Listen("onClick = #save; onOK = #query") registers each handler on whatever its
        # selector matches when the composer is applied. A selector that matches nothing
        # registers nothing and says nothing: the page renders and the event does nothing.
        # Only a bare #id is judged, for the same reason as @Wire above.
        if not opaque:
            for match in WIRE_LISTEN.finditer(source):
                if not in_top_level_class(match.start()):
                    continue
                line = source.count('\n', 0, match.start(1)) + 1
                for clause in match.group(1).split(';'):
                    event, _, selectors = clause.partition('=')
                    for selector in selectors.split(','):
                        selector = selector.strip()
                        if not re.fullmatch(r'#[A-Za-z_][\w-]*', selector):
                            continue
                        if selector[1:] not in id_to_tag:
                            errors.append(
                                f"Line {line}: @Listen(\"{clause.strip()}\") names id "
                                f"'{selector[1:]}', which no component in {zul_path.name} declares. "
                                f"The handler is never registered, so {event.strip() or 'the event'} "
                                f"does nothing.")

        return len(errors) == 0, errors

    except Exception as e:
        return False, [f"Controller cross-check error: {e}"]


ZUL_COMMAND = re.compile(r'@\s*command\s*\(\s*([\'"])([^\'"]+)\1')
JAVA_COMMAND_ANNOTATION = re.compile(r'@Command\b(\s*\(([^)]*)\))?')
JAVA_METHOD_NAME = re.compile(r'\b([A-Za-z_]\w*)\s*\(')
JAVA_ANNOTATION = re.compile(r'@\w+(?:\s*\([^)]*\))?')
# A base class may declare the commands or the doAfterCompose this file does not show.
FRAMEWORK_BASES = {"Object", "SelectorComposer", "GenericForwardComposer", "GenericComposer"}


def _strip_java_comments(source: str) -> str:
    blank = lambda m: re.sub(r'[^\n]', ' ', m.group(0))
    source = re.sub(r'/\*.*?\*/', blank, source, flags=re.S)
    return re.sub(r'//[^\n]*', blank, source)


def _decapitalize(name: str) -> str:
    """java.beans.Introspector.decapitalize: getURL() is property URL, getName() is name."""
    if len(name) > 1 and name[0].isupper() and name[1].isupper():
        return name
    return name[:1].lower() + name[1:]


START_TAG = re.compile(r'<([\w:]+)((?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|\'[^\']*\'))*)\s*/?>')
TAG_ATTR = re.compile(r'([\w:.-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
SET_MODEL = re.compile(r'\b([A-Za-z_]\w*)\s*\.\s*setModel\s*\(')
CHART_SERIES = re.compile(r'\bnew\s+Series\b|\.getSeries\s*\(')
COMPOSER_BASE = re.compile(r'\bextends\s+(?:[\w.]+\.)?(?:SelectorComposer|GenericForwardComposer)\b')


def _type_argument_count(source: str, open_at: int) -> int:
    """Top-level type arguments in the <...> whose '<' is at `open_at`; 0 for a diamond."""
    depth, count, empty = 0, 1, True
    for ch in source[open_at:]:
        if ch == '<':
            depth += 1
        elif ch == '>':
            depth -= 1
            if depth == 0:
                return 0 if empty else count
        elif depth == 1 and ch == ',':
            count += 1
        elif not ch.isspace():
            empty = False
    return count


def _model_advisories(zul_text: str, source: str, ctrl_name: str) -> list[str]:
    """
    Model and chart mistakes that compile, validate and render without an error
    (controller-guidelines.md, charts-guidelines.md):
      - setModel() on a component the ZUL marks multiple="true", with no setMultiple(true)
        anywhere: setModel copies the model's own flag, and ListModelList is single-select,
        so the ZUL's multiple is lost (a checkmark listbox shows radio buttons)
      - setSelectedIndex()/setSelectedItem() on a component that is given a model: the
        selection belongs to the model (addToSelection)
      - Series on an MVVM page's chart: the binder reaches a chart only through model=,
        so the chart renders empty and nothing reports why
      - GroupsModelArray with other than four type arguments: the createGroupHead /
        createGroupFoot overrides stop matching what they are meant to override
    """
    advisories = []
    modelled = set(SET_MODEL.findall(source))

    # Field names the ZUL's multiple="true" components are wired to.
    wired = {}
    for match in WIRE_FIELD.finditer(source):
        selector, _, field_name = match.groups()
        target = selector.strip()[1:] if selector and selector.strip().startswith('#') else field_name
        wired.setdefault(target, field_name)
    if 'setMultiple(true)' not in source.replace(' ', ''):
        for tag in START_TAG.finditer(zul_text):
            attrs = {m.group(1): m.group(2) if m.group(2) is not None else m.group(3)
                     for m in TAG_ATTR.finditer(tag.group(2))}
            field_name = wired.get(attrs.get('id', ''))
            if attrs.get('multiple') == 'true' and field_name in modelled:
                advisories.append(
                    f"{ctrl_name}: {field_name}.setModel(...) on <{tag.group(1)} "
                    f"id=\"{attrs['id']}\" multiple=\"true\">, and nothing calls "
                    f"setMultiple(true). setModel copies the model's own flag and ListModelList "
                    f"is single-select, so the ZUL's multiple is lost. Call "
                    f"model.setMultiple(true) before setModel.")

    for field_name in sorted(modelled):
        call = re.search(rf'\b{field_name}\s*\.\s*(setSelectedIndex|setSelectedItem)\s*\(', source)
        if call:
            line = source.count('\n', 0, call.start()) + 1
            advisories.append(
                f"{ctrl_name} line {line}: {field_name}.{call.group(1)}(...) on a component that "
                f"is given a model. Select through the model instead: "
                f"model.addToSelection(item).")

    series = CHART_SERIES.search(source)
    if (series and re.search(r'\bviewModel\s*=', zul_text) and re.search(r'<charts\b', zul_text)
            and not COMPOSER_BASE.search(source)):
        line = source.count('\n', 0, series.start()) + 1
        advisories.append(
            f"{ctrl_name} line {line}: Series on an MVVM page's <charts>. The binder reaches a "
            f"chart only through model=\"@load(vm.x)\", so this chart renders empty. Return a "
            f"ChartsModel instead (DefaultCategoryModel, DefaultPieModel).")

    for match in re.finditer(r'\bGroupsModelArray\s*<', source):
        count = _type_argument_count(source, match.end() - 1)
        if count and count != 4:
            line = source.count('\n', 0, match.start()) + 1
            advisories.append(
                f"{ctrl_name} line {line}: GroupsModelArray with {count} type argument(s). It "
                f"takes four type arguments <data, head, foot, element>; with fewer, the "
                f"createGroupHead/createGroupFoot overrides no longer match.")
    return advisories


# Components that take a `model` and keep the selection in it.
SELECTING_MODEL_COMPONENTS = {"combobox", "listbox", "selectbox", "chosenbox"}
MODEL_BINDING = re.compile(r'@\s*(?:load|init|bind)\s*\(\s*(\w+)\.(\w+)\s*\)')
LIST_MODEL_GETTER = re.compile(
    r'\bpublic\s+ListModel\w*\b[^(){};=]*?\s+(?:get|is)([A-Z]\w*)\s*\(\s*\)')
LIST_MODEL_FIELD = re.compile(
    r'\b(?:(public)\s+)?(?:(?:private|protected|static|final)\s+)*ListModel\w*\b(?:<[^;=()]*>)?\s+'
    r'([A-Za-z_]\w*)\s*[;=]')


def _list_model_properties(source: str) -> set[str]:
    """ViewModel properties whose value is a ListModel: a getter that returns one, a getter
    that returns a ListModel field as it is, or a public ListModel field."""
    properties = {_decapitalize(m.group(1)) for m in LIST_MODEL_GETTER.finditer(source)}
    for match in LIST_MODEL_FIELD.finditer(source):
        public, name = match.groups()
        getter = rf'\b(?:get|is){name[:1].upper()}{name[1:]}\s*\(\s*\)\s*\{{\s*return\s+(?:this\.)?{name}\s*;'
        if public or re.search(getter, source):
            properties.add(name)
    return properties


def _local_name(tag: str) -> str:
    return tag.split('}')[-1]


def _models_inside_templates(elem, in_template: bool = False):
    """(element, model attribute value) for each selecting component that has a model and a
    <template> ancestor -- a component the binder creates once per item."""
    if not isinstance(elem.tag, str):
        return
    tag = _local_name(elem.tag)
    model = next((v for k, v in elem.attrib.items() if _local_name(k) == "model"), None)
    if in_template and tag in SELECTING_MODEL_COMPONENTS and model:
        yield elem, model
    for child in elem:
        yield from _models_inside_templates(child, in_template or tag == "template")


def _shared_model_advisories(zul_path: Path, vm_id: str, source: str, ctrl_name: str) -> list[str]:
    """
    A dropdown or list repeated in every row of a <template> whose model is a ListModelList:
    the model holds the selection, so one instance bound in every row is one selection for
    all rows (controller-guidelines.md). A plain List makes the binder wrap one per component.
    """
    shared = _list_model_properties(source)
    if not shared:
        return []
    try:
        try:
            from lxml import etree
            root = etree.parse(str(zul_path)).getroot()
        except ImportError:
            root = ET.parse(zul_path).getroot()
    except Exception:
        return []
    advisories = []
    for elem, model in _models_inside_templates(root):
        binding = MODEL_BINDING.search(model)
        if not binding or binding.group(1) != vm_id or binding.group(2) not in shared:
            continue
        line = getattr(elem, "sourceline", None)
        where = f"{zul_path.name} line {line}: " if line else f"{zul_path.name}: "
        advisories.append(
            f'{where}<{_local_name(elem.tag)} model="{model.strip()}"> sits inside a <template>, '
            f'and {binding.group(2)} is a ListModel in {ctrl_name}. One ListModel bound in '
            f'every row shares one selection across rows. Return a plain List (the binder wraps '
            f'one per component) or build a ListModelList per row.')
    return advisories


def check_controller_contract(zul_path: Path, controller_path: Path) -> tuple[list[str], list[str]]:
    """
    Layer 7, second half: what the controller must provide for the page to work.

    Errors:
      - @command('x') in the ZUL that names no command in the ViewModel. The binder
        looks the name up when the event fires and finds nothing to run, so the button
        does nothing useful. Silent when the class has a @DefaultCommand, extends a
        class of its own (the command may live there), or the page has more than one
        viewModel (the command may belong to another). @global-command is never
        judged: it reaches every ViewModel on the desktop.
      - a doAfterCompose override that never calls super.doAfterCompose(comp): the
        Composer's own wiring and event listening are what the super call performs,
        so every @Wire field stays null and no @Listen fires.
    Advisory:
      - vm.xxx in a @load/@bind/@save/@init binding that the ViewModel has no getter,
        public field or public method for. The binder throws PropertyNotFoundException
        when it evaluates the binding (debug eval C3). Only the first segment after the
        ViewModel id is judged, under the same conditions as @command, and not at all when
        the class uses Lombok or implements Map. Advisory until it has run without false
        positives for a while (D4).
      - a combobox/listbox/selectbox/chosenbox inside a <template> whose model binding reads a
        ViewModel property that is a ListModel: every row shares that model's one selection.
      - a controller with no event handler at all (no @Command, @GlobalCommand,
        @Listen, onXxx method or addEventListener, and no @bind/@save in the ZUL) --
        Step 4 (steps/4-controller.md) asks for at least one.
    """
    errors: list[str] = []
    advisories: list[str] = []
    try:
        source = _strip_java_comments(controller_path.read_text(encoding='utf-8', errors='replace'))
        zul_text = zul_path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return [], []
    zul_text = re.sub(r'<!--.*?-->', '', zul_text, flags=re.S)

    extends = re.search(r'\bclass\s+\w+(?:\s*<[^{]*?>)?\s+extends\s+([\w.]+)', source)
    base = extends.group(1).rsplit('.', 1)[-1] if extends else "Object"
    own_base = base not in FRAMEWORK_BASES

    # Commands the ViewModel declares: @Command("a") / @Command({"a","b"}) name them,
    # a bare @Command names the method; since 9.5 any public method answers @('x').
    declared = set(re.findall(r'\bpublic\s+[\w<>\[\],.\s]+?\s+([A-Za-z_]\w*)\s*\(', source))
    for match in JAVA_COMMAND_ANNOTATION.finditer(source):
        if match.group(2) and re.search(r'"', match.group(2)):
            declared.update(re.findall(r'"([^"]+)"', match.group(2)))
        else:
            tail = JAVA_ANNOTATION.sub(' ', source[match.end():match.end() + 400])
            method = JAVA_METHOD_NAME.search(tail)
            if method:
                declared.add(method.group(1))

    used = []
    # `@\s*command` cannot match @global-command, which is never judged (see above).
    for m in ZUL_COMMAND.finditer(zul_text):
        line = zul_text.count('\n', 0, m.start()) + 1
        used.append((m.group(2), line))
    view_models = len(re.findall(r'\bviewModel\s*=', zul_text))
    judge_commands = (used and view_models == 1 and not own_base
                      and '@DefaultCommand' not in source)
    if judge_commands:
        for name, line in used:
            if name not in declared:
                errors.append(
                    f"{zul_path.name} line {line}: @command('{name}') -- {controller_path.name} "
                    f"declares no command named '{name}', so the event runs nothing. Add "
                    f"@Command public void {name}() to the ViewModel, or fix the name in the ZUL.")

    vm_id = re.search(r'viewModel\s*=\s*"[^"]*@id\s*\(\s*\'(\w+)\'', zul_text)
    # The controller may be the page's Composer while the viewModel is another class.
    names_this_class = re.search(r'viewModel\s*=\s*"[^"]*\b' + re.escape(controller_path.stem)
                                 + r'\b', zul_text)
    judge_paths = (vm_id and names_this_class and view_models == 1 and not own_base
                   and not re.search(r'@(Data|Getter|Value)\b|\bimplements\s+[^{]*\bMap\b', source))
    if judge_paths:
        properties = {_decapitalize(m.group(2)) for m in re.finditer(
            r'\bpublic\s+[\w<>\[\],.?\s]+?\s+(get|is)([A-Z]\w*)\s*\(\s*\)', source)}
        fields = set(re.findall(r'\bpublic\s+(?!class\b)[\w<>\[\],.?\s]+?\s+([A-Za-z_]\w*)\s*[;=]', source))
        reference = re.compile(r'(?<![\w.])' + vm_id.group(1) + r'\.([A-Za-z_]\w*)(\s*\()?')
        for attr in re.finditer(r'\s[\w:.-]+\s*=\s*"([^"]*)"', zul_text):
            value = attr.group(1)
            if not re.search(r'@\s*(load|bind|save|init)\s*\(', value):
                continue
            value = re.sub(r"'[^']*'", lambda m: ' ' * len(m.group(0)), value)
            line = zul_text.count('\n', 0, attr.start(1)) + 1
            for ref in reference.finditer(value):
                name, call = ref.group(1), ref.group(2)
                known = declared if call else properties | fields
                if name in known:
                    continue
                if call:
                    missing = f"no public method {name}()"
                else:
                    cap = name[:1].upper() + name[1:]
                    missing = f"no getter get{cap}() / is{cap}() and no public field {name}"
                advisories.append(
                    f"{zul_path.name} line {line}: {vm_id.group(1)}.{name} -- {controller_path.name} "
                    f"has {missing}, so the binding throws PropertyNotFoundException. Fix the name "
                    f"in the ZUL, or add the getter to the ViewModel.")

    if vm_id and names_this_class and view_models == 1:
        advisories.extend(_shared_model_advisories(zul_path, vm_id.group(1), source,
                                                   controller_path.name))

    override = re.search(r'\bvoid\s+doAfterCompose\s*\(', source)
    if override and not own_base and 'super.doAfterCompose' not in source:
        line = source.count('\n', 0, override.start()) + 1
        errors.append(
            f"Line {line}: doAfterCompose never calls super.doAfterCompose(comp). The super call "
            f"is what wires @Wire fields and registers @Listen handlers -- without it every wired "
            f"field stays null. Call it first in the method.")

    advisories.extend(_model_advisories(zul_text, source, controller_path.name))

    # A two-way binding in the ZUL is MVVM's way of reacting to input (a row selection
    # bound to a setter), so it counts as a handler as much as a @Command does.
    if not re.search(r'@(Command|GlobalCommand|Listen|DefaultCommand)\b'
                     r'|\bvoid\s+on[A-Z]\w*\s*\(|addEventListener\s*\(', source) \
            and not re.search(r'@\s*(bind|save)\s*\(', zul_text):
        advisories.append(
            f"{controller_path.name} handles no event (no @Command, @Listen, onXxx method or "
            f"addEventListener). Give it at least one working handler on something the page has "
            f"-- the Save button, a row selection, the search box.")
    return errors, advisories
