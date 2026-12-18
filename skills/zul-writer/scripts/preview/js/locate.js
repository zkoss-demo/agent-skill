// Resolves one --click / --type locator to a DOM node and marks it with data-preview-click, so the
// caller can hand Playwright a plain attribute selector. One of these kinds (see locate.py):
//   zk      selector = a ZK client selector (`@radio[label="Escalated"]`, `$rows > @row @button`)
//   id-css  name = a ZUL id, rest = CSS inside that widget's DOM (`> tr:nth-child(2) button`)
//   text    text = what the user reads on the control
//   marked  the node a caller already marked with `mark` (a plain CSS match)
// `purpose` ("type" or "select") says the node is to be typed into or chosen from: a node that is
// not itself a form control is then replaced by the control it names (see controlNamedBy).
// Returns true when a node was marked.
//   controls  no node is marked; returns the form controls on the page, for a suggestion after
//             a miss: [{id, name, label, typable, selectable}] in document order
({kind, selector, name, rest, text, mark, purpose}) => {
  const SCOPE_ATTRIBUTE = 'data-preview-scope';
  const CLICKABLE = 'button, a, input[type=button], input[type=submit], '
      + '[role=button], [role=tab], [role=menuitem]';
  const EXACT = 0;
  const CONTAINS = 1;
  const BY_ROLE = {clickable: 0, label: 1, other: 2};

  const widgetOf = (node) => (window.zk && zk.Widget ? zk.Widget.$(node, {exact: true}) : null);

  // The node a user clicks for a widget: a checkbox or radio is a span around a hidden <input>
  // and two <label>s: the empty one draws the box, the one with the words takes the click.
  const clickableNodeOf = (node) => {
    const widget = widgetOf(node);
    const isChoice = widget && (widget.widgetName === 'checkbox' || widget.widgetName === 'radio');
    if (!isChoice) {
      return node;
    }
    const labels = Array.from(node.querySelectorAll('label[for]'));
    return labels.find((label) => label.textContent.trim()) || labels[0] || node;
  };

  const byZkSelector = () => {
    try {
      const found = window.jq(selector)[0];
      return found ? clickableNodeOf(found) : null;
    } catch (e) {
      return null;
    }
  };

  const rootOfZulId = () => {
    const widget = window.zk && zk.Widget && zk.Widget.$ ? zk.Widget.$('$' + name) : null;
    return widget && widget.$n ? widget.$n() : null;
  };

  // A ZUL id is not in the DOM (ZK generates the ids), so ask ZK for the widget, mark its root
  // node and let CSS reach inward from the mark. That keeps `$x > y`, `$x + y` and `$x ~ y` valid:
  // the combinator needs something on its left, and the mark is it.
  const byIdAndCss = () => {
    const root = rootOfZulId();
    if (!root || !rest) {
      return root && clickableNodeOf(root);
    }
    root.setAttribute(SCOPE_ATTRIBUTE, '');
    try {
      return document.querySelector('[' + SCOPE_ATTRIBUTE + '] ' + rest);
    } catch (e) {
      return null;
    } finally {
      root.removeAttribute(SCOPE_ATTRIBUTE);
    }
  };

  const words = (el) => {
    const isButtonInput = el.tagName === 'INPUT' && /^(button|submit|reset)$/.test(el.type);
    const own = isButtonInput ? el.value : Array.from(el.childNodes)
        .filter((child) => child.nodeType === Node.TEXT_NODE)
        .map((child) => child.textContent).join(' ');
    return own.replace(/\s+/g, ' ').trim().toLowerCase();
  };

  const isShown = (el) => el.getClientRects().length > 0
      && getComputedStyle(el).visibility !== 'hidden';

  // The words may sit in a span inside the button; the button is what takes the click.
  const rankedMatch = (el, wanted) => {
    const target = el.closest(CLICKABLE) || el;
    const role = target.matches(CLICKABLE) ? BY_ROLE.clickable
        : target.tagName === 'LABEL' ? BY_ROLE.label : BY_ROLE.other;
    return {target, fit: words(el) === wanted ? EXACT : CONTAINS, role};
  };

  // The clickable element whose own text or label reads `text`: exact before contains, then
  // buttons and links before a label, a label before any other element holding the words.
  const byText = () => {
    const wanted = text.trim().toLowerCase();
    const matches = Array.from(document.body.querySelectorAll('*'))
        .filter((el) => words(el).includes(wanted) && isShown(el))
        .map((el) => rankedMatch(el, wanted))
        .sort((a, b) => (a.fit - b.fit) || (a.role - b.role));
    const targets = matches.map((match) => match.target);
    // To type or choose, the words that count are the ones that label a control.
    const naming = purpose && targets.find((target) => isControl(target) || controlNamedBy(target));
    return naming || targets[0] || null;
  };

  // --- the form control a label names -----------------------------------------------------------
  // Widgets a user fills in or chooses from. A listbox counts only as mold="select" (a <select>).
  const TYPABLE_WIDGETS = ['textbox', 'intbox', 'decimalbox', 'doublebox', 'longbox', 'datebox',
      'timebox', 'spinner', 'doublespinner', 'combobox', 'bandbox'];
  const SELECTABLE_WIDGETS = ['combobox', 'bandbox', 'chosenbox', 'selectbox', 'listbox'];
  const CONTROL_WIDGETS = TYPABLE_WIDGETS.concat(['chosenbox', 'selectbox', 'listbox']);
  const NATIVE_CONTROL = 'input:not([type=hidden], [type=checkbox], [type=radio], [type=button], '
      + '[type=submit], [type=reset], [type=image], [type=file]), select, textarea';

  // The widget that owns `node` and is a form control, or null.
  const controlWidgetOf = (node) => {
    const widget = window.zk && zk.Widget ? zk.Widget.$(node) : null;
    const owner = widget && widget.$n ? widget.$n() : null;
    if (!owner || !CONTROL_WIDGETS.includes(widget.widgetName)) {
      return null;
    }
    return widget.widgetName !== 'listbox' || owner.tagName === 'SELECT' ? widget : null;
  };

  const isControl = (node) => !!controlWidgetOf(node) || node.matches(NATIVE_CONTROL);

  const isEditable = (input) => !input.readOnly && !input.disabled;

  // The node the step acts on: the text field to type into, or the dropdown to open.
  const nodeForPurpose = (control) => {
    const root = control.widgetName ? control.$n() : control;
    if (purpose === 'select') {
      return root;
    }
    return root.matches('input, textarea') ? root : root.querySelector('input, textarea') || root;
  };

  const isTypable = (control) => {
    const root = control.$n();
    const input = root.matches('input, textarea') ? root : root.querySelector('input, textarea');
    return TYPABLE_WIDGETS.includes(control.widgetName) && !!input && isEditable(input);
  };

  // Controls in document order, each as its widget (or, for plain HTML, the element itself).
  const allControls = () => {
    const found = [];
    const seenRoots = new Set();
    for (const el of document.body.querySelectorAll('*')) {
      const widget = controlWidgetOf(el);
      const control = widget || (el.matches(NATIVE_CONTROL) && !widgetOf(el) ? el : null);
      const root = widget ? widget.$n() : control;
      if (control && !seenRoots.has(root) && isShown(root)) {
        seenRoots.add(root);
        found.push(control);
      }
    }
    return found;
  };

  const FOLLOWING = Node.DOCUMENT_POSITION_FOLLOWING;
  const followsAndIsOutside = (label, control) => {
    const root = control.widgetName ? control.$n() : control;
    return !!(label.compareDocumentPosition(root) & FOLLOWING) && !label.contains(root);
  };

  // The control a label names: the one its HTML `for` points at; otherwise the first control
  // after the label in its parent, widening to the grandparent and so on -- so the next one in
  // the same row, else the first below it in the same container.
  const controlNamedBy = (label) => {
    const forId = label.getAttribute('for');
    const target = forId && document.getElementById(forId);
    if (target) {
      const inside = Array.from(target.querySelectorAll('*')).concat([target]);
      const owner = inside.map(controlWidgetOf).find(Boolean);
      return owner || (target.matches(NATIVE_CONTROL) ? target : null);
    }
    const controls = allControls();
    for (let box = label.parentElement; box; box = box.parentElement) {
      const next = controls.find((control) => followsAndIsOutside(label, control)
          && box.contains(control.widgetName ? control.$n() : control));
      if (next) {
        return next;
      }
    }
    return null;
  };

  const forPurpose = (node) => {
    if (!purpose || isControl(node)) {
      return node;
    }
    const control = controlNamedBy(node);
    return control ? nodeForPurpose(control) : node;
  };

  // A label's words, for naming the control it labels.
  const labelsInOrder = () => Array.from(document.body.querySelectorAll('*'))
      .filter((el) => {
        const widget = widgetOf(el);
        return isShown(el) && (el.tagName === 'LABEL' || (widget && widget.widgetName === 'label'));
      });

  const listControls = () => {
    const labelOf = new Map();
    for (const label of labelsInOrder()) {
      const control = controlNamedBy(label);
      const words = label.textContent.replace(/\s+/g, ' ').trim();
      if (control && words) {
        labelOf.set(control, words);
      }
    }
    return allControls().map((control) => ({
      id: control.id || null,
      name: control.widgetName || control.tagName.toLowerCase(),
      label: labelOf.get(control) || null,
      typable: control.widgetName ? isTypable(control)
          : control.matches('input, textarea') && isEditable(control),
      selectable: control.widgetName ? SELECTABLE_WIDGETS.includes(control.widgetName)
          : control.tagName === 'SELECT',
    }));
  };

  if (kind === 'controls') {
    return listControls();
  }
  const marked = () => document.querySelector('[data-preview-click="' + mark + '"]');
  const found = {zk: byZkSelector, 'id-css': byIdAndCss, text: byText, marked}[kind]();
  const node = found && forPurpose(found);
  if (!node) {
    return false;
  }
  node.setAttribute('data-preview-click', mark);
  return true;
}
