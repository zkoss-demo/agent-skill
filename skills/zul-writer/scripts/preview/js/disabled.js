(collectCap) => {
  const zk = window.zk;
  const WANTED = {button: 1, toolbarbutton: 1, menuitem: 1};
  const items = [];
  let total = 0;
  const zulTag = (w) => {
    const cls = String(w.className || w.widgetName || '');
    return cls.substring(cls.lastIndexOf('.') + 1).toLowerCase();
  };
  const prop = (w, name) => {
    const cap = name.charAt(0).toUpperCase() + name.slice(1);
    for (const getter of ['get' + cap, 'is' + cap]) {
      try {
        if (typeof w[getter] === 'function') {
          const v = w[getter]();
          if (v != null && String(v) !== '') return String(v);
        }
      } catch (e) {}
    }
    return '';
  };
  const snip = (s, n) => (s.length > n ? s.slice(0, n - 1) + '…' : s);
  // Same rule as the LAYOUT locator: the author's own id when there is one, never a
  // generated one, so the line always names something findable in the .zul.
  const locator = (w, tag, label) => {
    if (w.id && w.id !== w.uuid) return tag + '#' + w.id;
    return label ? tag + '[label="' + snip(label, 40) + '"]' : tag;
  };
  const hidden = (w) => {
    try { return typeof w.isVisible === 'function' && w.isVisible() === false; } catch (e) { return false; }
  };
  // A control inside a hidden pane is not on the first paint, and HIDDEN already says so.
  const shown = (w) => {
    for (let p = w; p; p = p.parent) if (hidden(p)) return false;
    return true;
  };

  // Walked as the WIDGET tree, not the DOM, for the same reason as STATE: with Enterprise
  // Edition's client render on demand a control in a closed section has no DOM element.
  const visit = (w) => {
    const tag = zulTag(w);
    if (WANTED[tag] && prop(w, 'disabled') === 'true' && shown(w)) {
      total++;
      if (items.length < collectCap) {
        const label = prop(w, 'label');
        items.push({tag: tag, locator: locator(w, tag, label), label: label});
      }
    }
    for (let c = w.firstChild; c; c = c.nextSibling) visit(c);
  };
  const desktops = (zk && zk.Desktop && zk.Desktop.all) || {};
  for (const id in desktops) visit(desktops[id]);
  return {total: total, items: items};
}
