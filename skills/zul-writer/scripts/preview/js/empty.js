(collectCap) => {
  const zk = window.zk;
  const MESH = {grid: 'row', listbox: 'listitem', tree: 'treeitem'};
  const items = [];
  let total = 0;
  const zulTag = (w) => {
    const cls = String(w.className || w.widgetName || '');
    return cls.substring(cls.lastIndexOf('.') + 1).toLowerCase();
  };
  const hasRows = (w, rowTag) => {
    for (let c = w.firstChild; c; c = c.nextSibling) {
      if (zulTag(c) === rowTag || hasRows(c, rowTag)) return true;
    }
    return false;
  };
  const emptyMessage = (w) => {
    try {
      const v = typeof w.getEmptyMessage === 'function' ? w.getEmptyMessage() : w._emptyMessage;
      return v == null ? '' : String(v);
    } catch (e) { return ''; }
  };
  const hidden = (w) => {
    try { return typeof w.isVisible === 'function' && w.isVisible() === false; } catch (e) { return false; }
  };
  const shown = (w) => {
    for (let p = w; p; p = p.parent) if (hidden(p)) return false;
    return true;
  };

  // The widget tree, not the DOM: a model-less list can render no body element at all, and
  // the widget still knows it holds no rows.
  const visit = (w) => {
    const tag = zulTag(w);
    if (MESH[tag] && shown(w) && !hasRows(w, MESH[tag])) {
      total++;
      if (items.length < collectCap) {
        items.push({tag: tag, id: (w.id && w.id !== w.uuid) ? w.id : '', message: emptyMessage(w)});
      }
    }
    for (let c = w.firstChild; c; c = c.nextSibling) visit(c);
  };
  const desktops = (zk && zk.Desktop && zk.Desktop.all) || {};
  for (const id in desktops) visit(desktops[id]);
  return {total: total, items: items};
}
