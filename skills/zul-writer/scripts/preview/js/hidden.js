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
  const hidden = (w) => {
    try { return typeof w.isVisible === 'function' && w.isVisible() === false; } catch (e) { return false; }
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
      items.push({tag: tag, id: (w.id && w.id !== w.uuid) ? w.id : '', text: text.slice(0, 40)});
    }
  }
  return {total: total, items: items};
}