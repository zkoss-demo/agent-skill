// The ZK widgets on the page that a user could aim at, for suggesting a locator after a miss:
// widget name, ZUL id, label and value, and whether the widget is on screen.
() => {
  const stringOrNull = (value) => (typeof value === 'string' && value ? value : null);

  const describe = (widget, node) => ({
    name: widget.widgetName,
    id: widget.id || null,
    label: widget.getLabel ? stringOrNull(widget.getLabel()) : null,
    value: widget.getValue ? stringOrNull(widget.getValue()) : null,
    shown: node.getClientRects().length > 0,
  });

  const described = [];
  const seen = new Set();
  for (const el of document.body.querySelectorAll('*')) {
    const widget = window.zk && zk.Widget ? zk.Widget.$(el, {exact: true}) : null;
    const node = widget && widget.$n ? widget.$n() : null;
    if (node && !seen.has(node)) {
      seen.add(node);
      described.push(describe(widget, node));
    }
  }
  return described;
}
