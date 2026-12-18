// Resolves one --click / --type locator to a DOM node and marks it with data-preview-click, so the
// caller can hand Playwright a plain attribute selector. One of three kinds (see locate.py):
//   zk      selector = a ZK client selector (`@radio[label="Escalated"]`, `$rows > @row @button`)
//   id-css  name = a ZUL id, rest = CSS inside that widget's DOM (`> tr:nth-child(2) button`)
//   text    text = what the user reads on the control
// Returns true when a node was marked.
({kind, selector, name, rest, text, mark}) => {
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
    return matches.length ? matches[0].target : null;
  };

  const node = {zk: byZkSelector, 'id-css': byIdAndCss, text: byText}[kind]();
  if (!node) {
    return false;
  }
  node.setAttribute('data-preview-click', mark);
  return true;
}
