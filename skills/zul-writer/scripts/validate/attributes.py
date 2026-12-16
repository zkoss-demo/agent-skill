"""Layer 3: attribute placement."""

from pathlib import Path


# Elements that forward any attribute they are given somewhere else -- to an
# included page or to a template -- so an undeclared name is the feature, not a
# mistake. The XSD has no way to express this, and a check that does not know it
# reports ZK's own documented examples as errors.
PASS_THROUGH_ATTRIBUTE_ELEMENTS = {"apply", "include"}


def build_attribute_map(
    xsd_path: Path,
) -> tuple[dict[str, set[str]], dict[str, list[str]], set[str]] | tuple[None, None, None]:
    """
    Parse the XSD to build per-element valid attribute maps.

    Returns:
        (element_attrs, attr_elements, wildcard_elements) where:
        - element_attrs: {element_name: {valid_attr_names}}
        - attr_elements: {attr_name: [element_names]} (reverse map for hints)
        - wildcard_elements: elements whose own type declares xs:anyAttribute, so
          any attribute name is legal on them and asking "is X accepted here" has
          no meaningful No answer
        Or (None, None, None) if lxml is unavailable.
    """
    try:
        from lxml import etree
    except ImportError:
        return None, None, None

    XS = "{http://www.w3.org/2001/XMLSchema}"

    tree = etree.parse(str(xsd_path))
    root = tree.getroot()

    # Step 1: Collect attributeGroup definitions
    raw_groups = {}  # name -> (direct_attrs, ref_groups)
    for ag in root.iterchildren(f'{XS}attributeGroup'):
        name = ag.get('name')
        if name is None:
            continue
        direct_attrs = set()
        ref_groups = []
        for child in ag:
            if child.tag == f'{XS}attribute':
                attr_name = child.get('name')
                if attr_name:
                    direct_attrs.add(attr_name)
            elif child.tag == f'{XS}attributeGroup':
                ref = child.get('ref')
                if ref:
                    ref_groups.append(ref)
        raw_groups[name] = (direct_attrs, ref_groups)

    # Resolve attributeGroups recursively
    resolved_groups = {}

    def resolve_group(name, visited=None):
        if visited is None:
            visited = set()
        if name in resolved_groups:
            return resolved_groups[name]
        if name in visited or name not in raw_groups:
            return set()
        visited.add(name)
        direct, refs = raw_groups[name]
        result = set(direct)
        for ref in refs:
            result |= resolve_group(ref, visited)
        resolved_groups[name] = result
        return result

    for name in raw_groups:
        resolve_group(name)

    # Step 2: Collect complexType definitions
    def collect_type_attrs(ct_elem):
        """Collect attributes from a complexType element (handles nested structures)."""
        attrs = set()
        for child in ct_elem:
            if child.tag == f'{XS}attribute':
                attr_name = child.get('name')
                if attr_name:
                    attrs.add(attr_name)
            elif child.tag == f'{XS}attributeGroup':
                ref = child.get('ref')
                if ref and ref in resolved_groups:
                    attrs |= resolved_groups[ref]
            elif child.tag in (f'{XS}complexContent', f'{XS}simpleContent'):
                # Handle type extension (e.g., toolbarbuttonType extends buttonType).
                # simpleContent is not an afterthought: every text-bearing element
                # keeps its attributes in there, so skipping it resolved <attribute>
                # and <zscript> to an empty set and made the tool answer "NOT
                # accepted" for <attribute name="...">, which is canonical ZUL.
                for ext in child:
                    if ext.tag == f'{XS}extension':
                        base = ext.get('base')
                        if base and base in type_attrs:
                            attrs |= type_attrs[base]
                        attrs |= collect_type_attrs(ext)
        return attrs

    def declares_wildcard(ct_elem) -> bool:
        """
        True when this type declares xs:anyAttribute itself.

        Deliberately not a search of the whole subtree: the shared zkAttrGroup
        carries an anyAttribute that every component inherits, so a recursive
        search would call every element a wildcard. Only a wildcard written into
        the element's own type means "this element really does take any name",
        which is how <custom-attributes> and <variables> are defined.
        """
        for child in ct_elem:
            if child.tag == f'{XS}anyAttribute':
                return True
            if child.tag in (f'{XS}complexContent', f'{XS}simpleContent'):
                for ext in child:
                    if ext.tag == f'{XS}extension' and declares_wildcard(ext):
                        return True
        return False

    type_attrs = {}  # type_name -> set of attr names
    # Two-pass: first collect all, then resolve extensions
    type_elems = {}
    for ct in root.iterchildren(f'{XS}complexType'):
        name = ct.get('name')
        if name is None:
            continue
        type_elems[name] = ct

    # Process types without extensions first, then with extensions
    for name, ct in type_elems.items():
        has_extension = ct.find(f'{XS}complexContent/{XS}extension') is not None
        if not has_extension:
            type_attrs[name] = collect_type_attrs(ct)
    for name, ct in type_elems.items():
        if name not in type_attrs:
            type_attrs[name] = collect_type_attrs(ct)

    wildcard_types = {name for name, ct in type_elems.items() if declares_wildcard(ct)}

    # Step 3: Map element names to valid attributes
    element_attrs = {}
    wildcard_elements = set()
    for elem in root.iterchildren(f'{XS}element'):
        name = elem.get('name')
        type_name = elem.get('type')
        if name and type_name and type_name in type_attrs:
            element_attrs[name] = type_attrs[type_name]
            if type_name in wildcard_types:
                wildcard_elements.add(name)

    # Elements whose arbitrary attributes are a documented feature rather than a
    # schema wildcard, so nothing in the XSD can be read to discover them:
    #   <include src="inner.zul" type="..."/>   passes type as a page argument
    #   <apply template="x" item="${each}"/>    passes item to the template
    # ZK's own reference documents both. Judging those names against a declared
    # list produces a confident No for the feature working as designed.
    wildcard_elements |= PASS_THROUGH_ATTRIBUTE_ELEMENTS & set(element_attrs)

    # Step 4: Build reverse map
    attr_elements = {}
    for elem_name, attrs in element_attrs.items():
        for attr in attrs:
            if attr not in attr_elements:
                attr_elements[attr] = []
            attr_elements[attr].append(elem_name)

    return element_attrs, attr_elements, wildcard_elements


def validate_attribute_placement(file_path: Path, xsd_path: Path) -> tuple[bool, list[str]]:
    """
    Layer 3: Check that attributes are used on components that support them.
    Catches misplaced attributes that XSD's anyAttribute wildcard allows through.

    The XSD uses xs:anyAttribute in zkAttrGroup which permits any unqualified
    attribute on any component. This check parses the XSD to determine which
    attributes each component actually declares, then flags mismatches.

    Returns:
        (True, []) if all attributes are correctly placed
        (False, [error_messages]) if misplaced attributes found
    """
    element_attrs, attr_elements, wildcard_elements = build_attribute_map(xsd_path)
    if element_attrs is None:
        return False, ["lxml is required for attribute placement check. Install with: pip install lxml"]

    try:
        from lxml import etree
    except ImportError:
        return False, ["lxml is required for attribute placement check."]

    errors = []
    ZUL_NS = "http://www.zkoss.org/2005/zul"
    all_known_attrs = set(attr_elements.keys())

    with open(file_path, 'rb') as f:
        doc = etree.parse(f)

    for elem in doc.iter():
        tag = elem.tag
        if not isinstance(tag, str) or '{' not in tag:
            continue
        ns, local = tag.split('}', 1)
        ns = ns[1:]

        if ns != ZUL_NS or local == 'zk':
            continue

        valid_attrs = element_attrs.get(local)
        if valid_attrs is None or local in wildcard_elements:
            continue

        for attr_name in elem.attrib:
            # Skip namespaced attributes (ca:, w:, client:, etc.)
            if '{' in attr_name:
                continue
            # Skip attributes not defined anywhere in XSD (truly custom)
            if attr_name not in all_known_attrs:
                continue
            if attr_name not in valid_attrs:
                line = elem.sourceline if hasattr(elem, 'sourceline') else '?'
                valid_on = sorted(attr_elements.get(attr_name, []))
                hint = f"Valid on: {', '.join(valid_on[:8])}"
                if len(valid_on) > 8:
                    hint += f" (+{len(valid_on) - 8} more)"
                errors.append(
                    f"Line {line}: Attribute '{attr_name}' is not supported on <{local}>. {hint}"
                )

    return len(errors) == 0, errors
