(collectCap) => {
  const zk = window.zk;
  const WANTED = {groupbox: 1, nav: 1, detail: 1, treeitem: 1};
  const items = [];
  // Counted over every match, not over the collected slice: above the cap the
  // header would otherwise split a true total into two numbers that do not sum to it.
  let total = 0, opened = 0;

  const zulTag = (w) => {
    const cls = String(w.className || w.widgetName || '');
    const last = cls.substring(cls.lastIndexOf('.') + 1);
    return last ? last.toLowerCase() : '';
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
    try {
      const f = w['_' + name];
      if (f != null && String(f) !== '') return String(f);
    } catch (e) {}
    return '';
  };
  const snip = (s, n) => (s.length > n ? s.slice(0, n - 1) + '\u2026' : s);
  const ownText = (el) => {
    const out = [];
    for (let i = 0; i < el.childNodes.length; i++) {
      const n = el.childNodes[i];
      if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim()) out.push(n.nodeValue);
    }
    return out.join(' ').replace(/\s+/g, ' ').trim();
  };
  // Same rule as the LAYOUT locator: the author's own id when there is one, never a
  // generated one, so the line always names something findable in the .zul.
  const locator = (w, tag, el) => {
    if (w.id && w.id !== w.uuid) return tag + '#' + w.id;
    for (const attr of ['title', 'label', 'value']) {
      const v = prop(w, attr);
      if (v) return tag + '[' + attr + '="' + snip(v, 40) + '"]';
    }
    const t = el ? snip((el.textContent || '').replace(/\s+/g, ' ').trim() || ownText(el), 30) : '';
    return t ? tag + ' "' + t + '"' : tag;
  };

  // A treeitem with no children cannot collapse, so reporting its `open` would be noise in
  // the one block whose whole value is being short enough to read. There is no
  // getTreechildren() to ask (measured: undefined on ZK 10.3) -- an item that can collapse
  // carries its Treechildren as its last child widget, and a leaf's last child is its own
  // Treerow.
  const collapsible = (w, tag) => {
    if (tag !== 'treeitem') return true;
    try {
      return !!w.lastChild && zulTag(w.lastChild) === 'treechildren';
    } catch (e) { return false; }
  };

  const isOpen = (w) => {
    const raw = prop(w, 'open');
    if (raw === 'true') return true;
    if (raw === 'false') return false;
    return null;                       // not a state this build exposes; reported as unknown
  };

  // Walked as the WIDGET tree, not the DOM: with Enterprise Edition's client render on
  // demand, an invisible div/window/panel/include, a closed groupbox/panel and an unselected
  // tabpanel ship an empty placeholder, so the widgets inside them have no DOM element at
  // all (measured: a groupbox inside a visible="false" div on 10.3 EE was missing from a DOM
  // scan and present on CE). The widgets themselves always exist, so the walk lists the same
  // components on either edition. It also reaches a treeitem directly, where a DOM scan only
  // finds its treerow.
  const visit = (w) => {
    const tag = zulTag(w);
    if (WANTED[tag] && collapsible(w, tag)) {
      const open = isOpen(w);
      if (open !== null) {
        total++;
        if (open) opened++;
        if (items.length < collectCap) {
          let el = null;
          try { el = w.$n() || null; } catch (e) {}
          items.push({state: open ? 'open' : 'closed', locator: locator(w, tag, el)});
        }
      }
    }
    for (let c = w.firstChild; c; c = c.nextSibling) visit(c);
  };
  const desktops = (zk && zk.Desktop && zk.Desktop.all) || {};
  for (const id in desktops) visit(desktops[id]);
  return {total: total, open: opened, items: items};
}