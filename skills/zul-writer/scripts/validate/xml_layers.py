"""Layers 1-2: namespace injection, fragment wrapping, XML well-formedness, XSD validation."""

import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .common import ZK_NS


def inject_default_namespace(file_path: Path) -> Path | None:
    """
    ZK's default namespace (http://www.zkoss.org/2005/zul) is implicit —
    ZUL files don't need to declare it. For XSD/attribute validation,
    inject it into a temp copy if missing.

    Returns temp file path if injection was needed, None if already present.
    """
    with open(file_path, 'r') as f:
        content = f.read()

    if f'xmlns="{ZK_NS}"' in content:
        return None

    # Find the first real element tag, skipping tag-like text inside comments
    # (<!-- ... -->) and processing instructions (<?...?>). A naive search
    # matches names such as <tabpanel inside a leading explanatory comment and
    # injects the namespace there, leaving the real root un-namespaced.
    skip_spans = [
        (m.start(), m.end())
        for m in re.finditer(r'<!--.*?-->|<\?.*?\?>', content, re.DOTALL)
    ]

    match = None
    for m in re.finditer(r'<([a-zA-Z][\w.-]*)', content):
        if not any(start <= m.start() < end for start, end in skip_spans):
            match = m
            break
    if not match:
        return None

    modified = content[:match.end()] + f' xmlns="{ZK_NS}"' + content[match.end():]

    tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.zul', delete=False)
    tmp.write(modified)
    tmp.close()
    return Path(tmp.name)


def wrap_fragment_in_zk(file_path: Path) -> Path | None:
    """
    Wrap a ZUL fragment in a namespaced <zk>...</zk> root.

    Multi-root ZUL fragments (several top-level components, e.g. content loaded
    via createComponents/<include>) are legal ZUL but not well-formed as a
    standalone XML document, so Layer 1 rejects them. Wrapping the body in a
    single <zk> root makes such fragments validatable without altering their
    meaning (the <zk> content model accepts any components).

    The <zk> open tag is inserted immediately before the first real element
    (after any leading PIs/comments) with no newline, so body line numbers are
    preserved in downstream error messages. Returns a temp file path, or None
    if no element is found.
    """
    with open(file_path, 'r') as f:
        content = f.read()

    skip_spans = [
        (m.start(), m.end())
        for m in re.finditer(r'<!--.*?-->|<\?.*?\?>', content, re.DOTALL)
    ]

    first = None
    for m in re.finditer(r'<([a-zA-Z][\w.-]*)', content):
        if not any(start <= m.start() < end for start, end in skip_spans):
            first = m
            break
    if first is None:
        return None

    pos = first.start()
    wrapped = content[:pos] + f'<zk xmlns="{ZK_NS}">' + content[pos:] + '</zk>'

    tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.zul', delete=False)
    tmp.write(wrapped)
    tmp.close()
    return Path(tmp.name)


def _double_dash_comment_line(text: str) -> int | None:
    """
    Find a comment whose body contains '--', which XML forbids. Java allows it,
    and the controller guidelines suggest '// --- section ---' separators, so the
    habit carries into ZUL and costs a validation round.

    Returns the 1-based line number of the offending comment, or None.
    """
    pos = 0
    while (start := text.find('<!--', pos)) != -1:
        end = text.find('-->', start + 4)
        body = text[start + 4:end if end != -1 else len(text)]
        if '--' in body:
            return text.count('\n', 0, start) + 1
        pos = (end + 3) if end != -1 else len(text)
    return None


def validate_xml_wellformedness(file_path: Path) -> tuple[bool, str | None]:
    """
    Layer 1: Check if the file is well-formed XML.
    Uses standard library - no external dependencies.

    Returns:
        (True, None) if valid
        (False, error_message) if invalid
    """
    try:
        ET.parse(file_path)
        return True, None
    except ET.ParseError as e:
        # Improve error message with context
        line_num, col_num = e.position
        error_msg = f"XML syntax error: {e.msg} at line {line_num}, column {col_num}"
        
        try:
            with open(file_path, 'r') as f:
                lines = f.readlines()
                if 0 < line_num <= len(lines):
                    # Show the problematic line
                    context_line = lines[line_num - 1].rstrip()
                    error_msg += f"\n  Line {line_num}: {context_line}"
                    error_msg += f"\n  {' ' * (len(str(line_num)) + 2 + col_num)}^"
                    
                    # Heuristic for unclosed tags on previous lines
                    if line_num > 1:
                        prev_line = lines[line_num - 2].strip()
                        if '<' in prev_line and '>' not in prev_line:
                            error_msg += f"\n  Hint: Line {line_num-1} appears to have an unclosed tag: {prev_line}"

                    # Heuristic for '--' inside a comment: expat only reports an
                    # "invalid token", which does not point at the real rule.
                    bad = _double_dash_comment_line(''.join(lines))
                    if bad is not None:
                        error_msg += (
                            f"\n  Hint: Line {bad} has '--' inside an XML comment."
                            " XML forbids that anywhere between <!-- and -->."
                            " Use '=' for separators: <!-- ===== left column ===== -->"
                        )
        except Exception:
            pass # Fallback to original message if file reading fails
            
        return False, error_msg
    except Exception as e:
        return False, f"Error reading file: {e}"


# The bundled XSD demands one of these static children the moment the component has any
# child at all; ZK itself does not. Adding the one named element satisfies the schema without
# changing the page -- measured on zul-10.xsd and zul-11.xsd (test/known-failures.txt, B1).
SCHEMA_STATIC_CHILD_WORKAROUND = {
    "tree": "an empty <treechildren/>",
    "listbox": "an empty <listhead/>",
    "grid": "an empty <columns/>",
}


def _known_false_positive_hint(error) -> str | None:
    """The workaround for a 'Missing child element(s)' on tree/listbox/grid, or None."""
    match = re.match(r"Element '\{[^}]*\}(\w+)': Missing child element", error.message)
    if not match or match.group(1) not in SCHEMA_STATIC_CHILD_WORKAROUND:
        return None
    tag = match.group(1)
    return (f"when <{tag}> holds only a <template> or literal items, this is a known false "
            f"positive of the bundled schema, which is stricter than ZK about its children. "
            f"Add {SCHEMA_STATIC_CHILD_WORKAROUND[tag]} and it passes "
            f"(a model still fills the component).")


def validate_xsd_schema(file_path: Path, xsd_source: str) -> tuple[bool, list[str]]:
    """
    Layer 2: Validate the ZUL file against an XSD schema.
    Requires lxml library.

    Args:
        file_path: Path to the ZUL file to validate
        xsd_source: URL or local file path to the XSD schema

    Returns:
        (True, []) if valid
        (False, [error_messages]) if invalid
    """
    try:
        from lxml import etree
    except ImportError:
        return False, ["lxml is required for XSD validation. Install with: pip install lxml"]

    import urllib.request
    import io

    errors = []

    try:
        # Determine if xsd_source is a URL or local file
        if xsd_source.startswith(('http://', 'https://')):
            # Fetch XSD schema via HTTP (handles redirects)
            with urllib.request.urlopen(xsd_source, timeout=30) as response:
                xsd_content = response.read()
            schema_doc = etree.parse(io.BytesIO(xsd_content))
        else:
            # Load from local file
            xsd_path = Path(xsd_source)
            if not xsd_path.exists():
                return False, [f"XSD file not found: {xsd_source}"]
            schema_doc = etree.parse(str(xsd_path))

        schema = etree.XMLSchema(schema_doc)

    except urllib.error.URLError as e:
        return False, [f"Failed to fetch XSD schema from {xsd_source}: {e}"]
    except etree.XMLSchemaParseError as e:
        # This often happens with ZK's official XSD due to duplicate definitions
        return False, [
            f"XSD schema has internal errors: {e}",
            "Note: ZK's official XSD may have issues. Consider:",
            "  1. Use --skip-xsd to skip schema validation",
            "  2. Use --xsd with a local corrected schema file"
        ]
    except Exception as e:
        return False, [f"Failed to load XSD schema: {e}"]

    try:
        # Parse and validate the ZUL file
        with open(file_path, 'rb') as f:
            doc = etree.parse(f)

        if schema.validate(doc):
            return True, []
        else:
            for error in schema.error_log:
                errors.append(f"Line {error.line}: {error.message}")
                hint = _known_false_positive_hint(error)
                if hint:
                    errors.append(f"  Hint: {hint}")
            return False, errors

    except etree.XMLSyntaxError as e:
        return False, [f"XML syntax error: {e}"]
    except Exception as e:
        return False, [f"Validation error: {e}"]


def collect_element_names(xsd_path: Path) -> set[str] | None:
    """Every component name the schema declares, including those whose type it
    does not resolve. Used to answer "does <x> exist" independently of whether
    the attribute map could be built for it."""
    try:
        from lxml import etree
    except ImportError:
        return None
    XS = "{http://www.w3.org/2001/XMLSchema}"
    root = etree.parse(str(xsd_path)).getroot()
    return {e.get('name') for e in root.iterchildren(f'{XS}element') if e.get('name')}
