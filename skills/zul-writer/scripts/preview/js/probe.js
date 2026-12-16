([selector, matchCap, htmlCap]) => {
  let nodes;
  try {
    if (selector.startsWith('$')) {
      // A ZUL id: ZK's DOM ids are generated uuids, so `$name` asks ZK for the widget whose
      // .zul id is `name`, and anything after the first space is CSS inside its root node.
      // Same spelling as --click (ZUL_ID_TARGET_JS in capture.py).
      const space = selector.indexOf(' ');
      const name = space < 0 ? selector.slice(1) : selector.slice(1, space);
      const inner = space < 0 ? '' : selector.slice(space + 1).trim();
      const w = window.zk && zk.Widget && zk.Widget.$ ? zk.Widget.$('$' + name) : null;
      const root = w && w.$n ? w.$n() : null;
      nodes = !root ? [] : inner ? Array.from(root.querySelectorAll(inner)) : [root];
    } else {
      nodes = Array.from(document.querySelectorAll(selector));
    }
  } catch (e) {
    // A malformed selector is the caller's typo, not a failed render: it comes back as
    // data on this object and is printed as such, never raised.
    return {error: String((e && e.message) || e)};
  }
  const shown = nodes.slice(0, matchCap).map((el) => {
    const cs = getComputedStyle(el);
    const before = getComputedStyle(el, '::before');
    const r = el.getBoundingClientRect();
    // The OPENING TAG only. A probe reports the element, not the subtree under it, and one
    // grid row's full outerHTML would bury the line the reader came for.
    const cut = el.outerHTML.indexOf('>');
    const open = cut === -1 ? el.outerHTML : el.outerHTML.slice(0, cut + 1);
    return {
      html: open.length > htmlCap ? open.slice(0, htmlCap) + '…' : open,
      rect: {x: Math.round(r.x), y: Math.round(r.y),
             w: Math.round(r.width), h: Math.round(r.height)},
      styles: {display: cs.display, position: cs.position, overflow: cs.overflow,
               fontFamily: cs.fontFamily, color: cs.color,
               backgroundColor: cs.backgroundColor,
               width: cs.width, height: cs.height, flex: cs.flex},
      // Reported only when there IS one. `content: none` is every ordinary element, and
      // printing it for all of them would bury the case this line exists for: an icon
      // glyph asked for in a font that cannot draw it.
      before: (before.content && before.content !== 'none')
              ? {content: before.content, fontFamily: before.fontFamily} : null,
    };
  });
  return {total: nodes.length, elements: shown};
}