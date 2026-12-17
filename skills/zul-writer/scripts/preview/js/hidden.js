(collectCap) => {
  const zk = window.zk;
  const items = [];
  let total = 0;
  const NON_VISUAL = {style: 1, script: 1, timer: 1};
  const widgetOf = (el) => {
    try { return (zk && zk.Widget && zk.Widget.$) ? zk.Widget.$(el) : null; } catch (e) { return null; }
  };
  const zulTag = (w) => {
    const cls = String(w.className || w.widgetName || '');
    return cls.substring(cls.lastIndexOf('.') + 1).toLowerCase();
  };
  // A row, or anything inside one, is one of many alike: a collapsed tree's children, a nested
  // list in every record. Those are repeated by the data, not placed by the author.
  const ROW = {row: 1, listitem: 1, treeitem: 1, treerow: 1};
  const inRow = (w) => {
    for (let p = w; p; p = p.parent) if (ROW[zulTag(p)]) return true;
    return false;
  };
  const hidden = (w) => {
    try { return typeof w.isVisible === 'function' && w.isVisible() === false; } catch (e) { return false; }
  };
  // The selector a --click or --probe can be given for a widget: `$id` when the .zul named it;
  // otherwise the shortest CSS path from the nearest ancestor that has an id (or from <body>)
  // that still lands on this widget's own node. ZK's DOM ids are generated, so a path built
  // from them would not survive the next render. '' when the widget has no node to point at
  // (Enterprise Edition draws a hidden region on demand).
  const ownId = (w) => (w.id && w.id !== w.uuid) ? w.id : '';
  const nodeOf = (w) => { try { return w.$n() || null; } catch (e) { return null; } };
  const step = (el, nth) => {
    const zClass = Array.prototype.find.call(el.classList, (c) => c.indexOf('z-') === 0);
    const named = zClass ? '.' + zClass : el.tagName.toLowerCase();
    if (!nth) return named;
    return named + ':nth-child(' + (Array.prototype.indexOf.call(el.parentElement.children, el) + 1) + ')';
  };
  const nearestAnchor = (w) => {
    for (let p = w.parent; p; p = p.parent) if (ownId(p) && nodeOf(p)) return p;
    return null;
  };
  // The shortest chain of steps below `root` whose first match is `el`: by class alone while that
  // is enough, by position among siblings when it is not.
  const pathWithin = (root, el) => {
    for (const nth of [false, true]) {
      const steps = [];
      for (let n = el; n && n !== root; n = n.parentElement) {
        steps.unshift(step(n, nth));
        const css = steps.join(' > ');
        if (root.querySelector(css) === el) return css;
      }
    }
    return '';
  };
  const addressOf = (w) => {
    if (ownId(w)) return '$' + ownId(w);
    const el = nodeOf(w);
    if (!el) return '';
    const anchor = nearestAnchor(w);
    const css = pathWithin(anchor ? nodeOf(anchor) : document.body, el);
    return css && (anchor ? '$' + ownId(anchor) + ' ' : '') + css;
  };
  // What a user clicks to show the component, when the client alone can do it: an unselected
  // tabpanel opens from its tab. Anything else reveals through the server, which the preview
  // never runs.
  const revealOf = (w) => {
    let tab = null;
    try { tab = typeof w.getLinkedTab === 'function' ? w.getLinkedTab() : null; } catch (e) {}
    if (!tab) return null;
    let label = '';
    try { label = String(tab.getLabel() || ''); } catch (e) {}
    return {locator: addressOf(tab), label: label.slice(0, 40)};
  };
  const all = document.querySelectorAll('body *');
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    const w = widgetOf(el);
    if (!w) continue;
    let root = false;
    // The uuid as well as $n(): on EE a hidden <div> ships as an empty client-render-on-
    // demand placeholder whose $n() is undefined (measured on 10.3 EE), while that
    // placeholder still carries the uuid as id.
    try { root = w.$n() === el || el.id === w.uuid; } catch (e) { root = el.id === w.uuid; }
    if (!root || !hidden(w)) continue;
    // Components that never draw anything are invisible by design, not by state.
    if (NON_VISUAL[zulTag(w)]) continue;
    let covered = false;
    for (let p = w.parent; p; p = p.parent) { if (hidden(p)) { covered = true; break; } }
    if (covered) continue;
    total++;
    if (items.length < collectCap) {
      const tag = zulTag(w);
      let text = '';
      for (const getter of ['getValue', 'getLabel', 'getTitle']) {
        try { if (!text && typeof w[getter] === 'function' && w[getter]()) text = String(w[getter]()); } catch (e) {}
      }
      items.push({tag: tag, id: ownId(w), text: text.slice(0, 40), locator: addressOf(w),
                  reveal: revealOf(w), repeated: inRow(w)});
    }
  }
  return {total: total, items: items};
}