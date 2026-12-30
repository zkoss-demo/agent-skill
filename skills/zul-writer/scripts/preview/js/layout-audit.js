({collectCap, fullPage, feedback}) => {
  const zk = window.zk;
  const findings = [], seen = new Set(), claimed = new Set();
  let total = 0;
  const px = (v) => Math.round(v);
  const all = Array.prototype.slice.call(document.querySelectorAll('body *'));
  // getComputedStyle is the audit's hot call and the ancestor walks re-ask for the same
  // elements over and over; memoizing it is what keeps a 12-finding page inside the budget.
  const styles = new WeakMap();
  const style = (el) => {
    if (styles.has(el)) return styles.get(el);
    let cs = null;
    try { cs = getComputedStyle(el); } catch (e) { cs = null; }
    styles.set(el, cs);
    return cs;
  };

  // display:none gives a subtree no boxes at all, so every descendant would measure
  // 0x0. A deliberately hidden region is not a layout defect.
  const hiddenCache = new WeakMap();
  const hiddenSomewhere = (el) => {
    if (hiddenCache.has(el)) return hiddenCache.get(el);
    let hidden = false;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      if (n.hasAttribute && n.hasAttribute('hidden')) { hidden = true; break; }
      const cs = style(n);
      if (cs && (cs.display === 'none' || cs.visibility === 'hidden')) { hidden = true; break; }
    }
    hiddenCache.set(el, hidden);
    return hidden;
  };

  const ownTextNodes = (el) => {
    const out = [];
    for (let i = 0; i < el.childNodes.length; i++) {
      const n = el.childNodes[i];
      if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim()) out.push(n);
    }
    return out;
  };
  const ownText = (el) => ownTextNodes(el).map((n) => n.nodeValue).join(' ')
                                          .replace(/\s+/g, ' ').trim();

  // --- locator -----------------------------------------------------------
  // `div#zk_comp_37` is useless to whoever has to fix the page, so every finding is
  // resolved back to the ZK widget that OWNS the node. No $n()===el test here on
  // purpose: the text-bearing node is often ZK's inner chrome, and the owning widget
  // is the answer the reader needs (`listheader[label="Done"]`, not `div "Done"`).
  const widgetOf = (el) => {
    try { return (zk && zk.Widget && zk.Widget.$) ? zk.Widget.$(el) : null; } catch (e) { return null; }
  };
  const isWidgetRoot = (el, w) => { try { return !!w && w.$n() === el; } catch (e) { return false; } };
  const zulTag = (w) => {
    const cls = String(w.className || w.widgetName || '');
    const last = cls.substring(cls.lastIndexOf('.') + 1);
    return last ? last.toLowerCase() : 'widget';
  };
  // Client-side widget state lives behind a generated getter with the value in `_name`,
  // so both are tried before giving up on an attribute.
  const prop = (w, name) => {
    const getter = 'get' + name.charAt(0).toUpperCase() + name.slice(1);
    try {
      if (typeof w[getter] === 'function') {
        const v = w[getter]();
        if (v != null && String(v) !== '') return String(v);
      }
      const f = w['_' + name];
      if (f != null && String(f) !== '') return String(f);
    } catch (e) {}
    return '';
  };
  const snip = (s, n) => (s.length > n ? s.slice(0, n - 1) + '\u2026' : s);
  const cssClass = (el) => {
    const list = (el.className && el.className.split) ? el.className.split(/\s+/).filter(Boolean) : [];
    for (const c of list) if (c.indexOf('z-') !== 0) return '.' + c;
    return list.length ? '.' + list[0] : '';
  };
  const locator = (el) => {
    const w = widgetOf(el);
    if (w) {
      const tag = zulTag(w);
      // w.id is the ZUL id and stays empty unless the author wrote one; the generated
      // id lives in w.uuid, and ZK copies it into id for a few widgets — hence the
      // inequality test. `label#pQr51` would be worse than no locator at all.
      if (w.id && w.id !== w.uuid) return tag + '#' + w.id;
      const attrs = ['label', 'value', 'title', 'placeholder'];
      for (let i = 0; i < attrs.length; i++) {
        const v = prop(w, attrs[i]);
        if (v) return tag + '[' + attrs[i] + '="' + snip(v, 40) + '"]';
      }
      const t = ownText(el);
      return tag + cssClass(el) + (t ? ' "' + snip(t, 30) + '"' : '');
    }
    const t = ownText(el);
    return el.tagName.toLowerCase() + cssClass(el) + (t ? ' "' + snip(t, 30) + '"' : '');
  };

  // `named` replaces the element locator for a finding that describes a group of elements.
  const record = (rule, el, detail, measured, named) => {
    const loc = named || locator(el);
    // Claim the node BEFORE the dedupe return: a second element sharing a locator is
    // still a node this rule matched, so it must not fall through to a later rule.
    // Two identical collapsed <a label="Settings"/> otherwise print one zero-size line
    // and one clipped-text line for what is one defect repeated.
    claimed.add(el);
    const key = rule + '|' + loc;
    if (seen.has(key)) return;      // dedupe by (rule, locator), insertion order kept
    seen.add(key);
    total += 1;
    if (findings.length < collectCap) {
      findings.push({rule: rule, locator: loc, detail: detail, measured: measured || {}});
    }
  };

  // Only `hidden` and `clip` count as clipping.
  // `auto` and `scroll` are deliberately NOT clippers: a scrollable region reaches
  // its content, so it is not a layout defect — and ZK's Grid/Listbox bodies are
  // overflow:auto, so the spec's literal "overflow is not visible" would fire on
  // every row of every data table in the corpus.
  const HARD = {hidden: 1, clip: 1};
  // EVERY clipping ancestor, intersected, and per axis -- not just the nearest one. What a text
  // run is actually visible inside is the intersection: a roomy overflow:hidden box nested in a
  // narrow one shows only what the narrow one allows, so stopping at the first clipper found
  // reported plainly cut text as fully visible. That was a false negative in the direction this
  // rule can least afford, because the LAYOUT block is documented to the agent as the browser's
  // own measurement -- an author who trusts it stops looking.
  //
  // Per axis because `overflow-x: hidden; overflow-y: auto` is real and common -- ZK's own mesh
  // bodies are built that way -- and folding it into one rectangle would clip vertically where
  // the browser actually scrolls, inventing a finding on every data table in the corpus.
  //
  // The walk narrows once it crosses an out-of-flow box: an absolutely positioned element is
  // clipped only by ancestors in its containing-block chain, and a fixed one by almost nothing,
  // so both are handled by dropping ancestors rather than by keeping them. Reaching further up
  // is only safe while it stays on the under-reporting side of the line.
  const clipRegionOf = (el) => {
    let left = -Infinity, right = Infinity, top = -Infinity, bottom = Infinity;
    let nearest = null, count = 0, needsPositioned = false;
    const container = blockContainerOf(el);
    for (let n = el; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
      const cs = style(n);
      if (!cs) continue;
      // Not text-overflow:ellipsis on its own: CSS gives that property no effect at all
      // while overflow is visible, so a box that really elides its text is already a
      // hidden|clip box and is caught here.
      const clips = HARD[cs.overflowX] || HARD[cs.overflowY];
      if (clips && (n === el || !needsPositioned || cs.position !== 'static')) {
        const box = paddingBox(n, cs);
        if (HARD[cs.overflowX]) {
          // An ellipsis box elides its own lines at the CONTENT edge, not where overflow
          // clips. Measured on a ZK 11 grid column (z-column-content, text-overflow:
          // ellipsis): "Line No." drew as "Lin..." at width 70px, reported as only 1px past
          // the padding box, and as "Line ..." at 85px, not reported at all.
          const x = (n === container && cs.textOverflow === 'ellipsis') ? contentBox(n, cs) : box;
          left = Math.max(left, x.left); right = Math.min(right, x.right);
        }
        if (HARD[cs.overflowY]) {
          top = Math.max(top, box.top); bottom = Math.min(bottom, box.bottom);
        }
        if (!nearest) nearest = {el: n, cs: cs};
        count += 1;
      }
      // Its own overflow has already been applied above; what stops here is the claim that
      // anything ABOVE a fixed box still clips it.
      if (cs.position === 'fixed') break;
      if (cs.position === 'absolute') needsPositioned = true;
    }
    return nearest ? {left: left, right: right, top: top, bottom: bottom,
                      nearest: nearest, count: count} : null;
  };
  // Text lying past the edge of a SCROLLING ancestor on the side where it is cut is not lost,
  // it is waiting to be scrolled to. Measured on a list in a scrolling body inside a hard-
  // clipping region: every row below the body's visible area measured as clipped by the
  // region (some with a negative box size), 79 findings for one working scroll. Rows cut off a
  // short list with no scrollbar are rows-out-of-view's business. Text a scroller shows in full
  // but a box of its own cuts still reaches the clip test, because that box is no scroller.
  const SCROLLS = {auto: 1, scroll: 1};
  const scrolledOut = (el, t, side) => {
    const vertical = (side === 'top' || side === 'bottom');
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = style(n);
      if (!cs || !SCROLLS[vertical ? cs.overflowY : cs.overflowX]) continue;
      const scrollable = vertical ? n.scrollHeight > n.clientHeight + 1
                                  : n.scrollWidth > n.clientWidth + 1;
      if (!scrollable) continue;
      const box = paddingBox(n, cs);
      const past = {left: box.left - t.left, right: t.right - box.right,
                    top: box.top - t.top, bottom: t.bottom - box.bottom};
      if (past[side] > 1) return true;
    }
    return false;
  };
  const hasBoxInside = (el) => {
    const kids = el.querySelectorAll('*');
    for (let i = 0; i < kids.length; i++) {
      const r = kids[i].getBoundingClientRect();
      if (r.width > 0.5 && r.height > 0.5) return true;
    }
    return false;
  };
  // The PADDING box, and this is the single most important measurement in the audit:
  // `overflow: hidden` clips to the padding box, not to the content box, so text may
  // spill out of the content box into the padding and still be fully visible. Measured:
  // ZK's div.z-listheader-content is 60px wide with 16px padding either side, so a 38px
  // "Done" overflows its 28px content box while the browser clips at 60px and the header
  // renders in full. Comparing against the content box reported it as truncated.
  // It is also what spec P1-3 asks escapes-parent to compare against.
  const paddingBox = (el, cs) => {
    const r = el.getBoundingClientRect();
    const n = (k) => parseFloat(cs.getPropertyValue(k)) || 0;
    return {
      left: r.left + n('border-left-width'),
      right: r.right - n('border-right-width'),
      top: r.top + n('border-top-width'),
      bottom: r.bottom - n('border-bottom-width'),
    };
  };

  // text-overflow acts on the lines of the block container the text sits in, so the
  // container is the nearest box that is not inline (an inline-block holds lines of its own).
  const blockContainerOf = (el) => {
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = style(n);
      if (cs && cs.display !== 'inline' && cs.display !== 'contents') return n;
    }
    return null;
  };
  const contentBox = (el, cs) => {
    const box = paddingBox(el, cs);
    const n = (k) => parseFloat(cs.getPropertyValue(k)) || 0;
    return {left: box.left + n('padding-left'), right: box.right - n('padding-right'),
            top: box.top + n('padding-top'), bottom: box.bottom - n('padding-bottom')};
  };

  // --- ink ---------------------------------------------------------------
  // Does anything RENDERABLE fall inside a rectangle? This is what separates a box whose edge
  // pokes out of its clipping parent from content the reader actually loses, and rule 3 needs
  // the distinction: measured on a status bar built as `hlayout` > inline-block dot + label
  // inside a borderlayout south, the hlayout's box overflows the region by a constant while
  // every pixel it contains stays visible, because the line box is taller than its own content.
  // That finding was reported identically at south heights 34, 52 and 64 -- an agent told to
  // trust the list has no way to act on a number that does not move.
  const TRANSPARENT = /^rgba\(.*,\s*0(\.0+)?\)$/;
  const paints = (el, cs) => {
    if (!cs) return false;
    const bg = cs.backgroundColor;
    if (bg && bg !== 'transparent' && !TRANSPARENT.test(bg)) return true;
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return true;
    const edges = ['Top', 'Right', 'Bottom', 'Left'];
    for (let i = 0; i < edges.length; i++) {
      if (cs['border' + edges[i] + 'Style'] !== 'none' &&
          parseFloat(cs['border' + edges[i] + 'Width']) > 0) return true;
    }
    return false;
  };
  // More than a hairline of real overlap, so a box that merely touches the strip edge does not
  // count as falling inside it.
  const overlaps = (r, s) => (Math.min(r.right, s.right) - Math.max(r.left, s.left) > 1) &&
                             (Math.min(r.bottom, s.bottom) - Math.max(r.top, s.top) > 1);
  const inkInside = (el, strip) => {
    if (paints(el, style(el))) return true;
    const nodes = ownTextNodes(el);
    if (nodes.length) {
      const range = document.createRange();
      range.setStartBefore(nodes[0]);
      range.setEndAfter(nodes[nodes.length - 1]);
      if (overlaps(range.getBoundingClientRect(), strip)) return true;
    }
    // Only reached for a candidate finding, which is rare, so the subtree walk is affordable.
    const kids = el.querySelectorAll('*');
    for (let i = 0; i < kids.length; i++) {
      const kid = kids[i];
      if (hiddenSomewhere(kid)) continue;
      if (!overlaps(kid.getBoundingClientRect(), strip)) continue;
      if (ownText(kid) || paints(kid, style(kid))) return true;
    }
    return false;
  };

  // --- rule 1: zero-size -------------------------------------------------
  // ZK WIDGET ROOTS ONLY. ZK's own chrome legitimately measures 0x0 — div.z-hlayout-inner
  // around an empty label does — and without this restriction a correct page reports
  // that chrome as a defect.
  // Rect-based, not clientWidth-based: clientWidth is 0 by CSS definition on
  // display:inline boxes, which is exactly what ZK renders <label> and <a> as, so the
  // spec's literal `clientWidth === 0` reported a plainly visible 14.9x20 icon link.
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    // Cheapest test first: zk.Widget.$() walks the DOM upwards, so it is only worth
    // asking about the handful of elements that actually measure zero.
    const r = el.getBoundingClientRect();
    if (r.width > 0.5 && r.height > 0.5) continue;
    if (hiddenSomewhere(el)) continue;
    if (!isWidgetRoot(el, widgetOf(el))) continue;
    const text = ownText(el);
    // Renderable content is text OR children, not the spec's `childElementCount > 0`:
    // a collapsed <a label="Settings"/> has zero element children, and it is the very
    // defect this rule is cited for.
    if (!text && el.childElementCount === 0) continue;
    // A widget root that does not clip and whose subtree still has a real box has not
    // vanished — the box simply lives one level down. Measured: every ZK borderlayout
    // region root (zul.layout.North and friends) is a class-less wrapper at 1270x0 whose
    // child div.z-north is 1270x60 and plainly visible. Without this test a correct
    // borderlayout page reports four findings. The clipping case is kept, because a
    // 0x0 overflow:hidden box really does erase whatever measures inside it.
    const cs = style(el);
    if (!(cs && (HARD[cs.overflowX] || HARD[cs.overflowY])) && hasBoxInside(el)) continue;
    record('zero-size', el,
           px(r.width) + 'x' + px(r.height) +
             (text ? ' with text but no box' : ' with ' + el.childElementCount + ' children'),
           {width: r.width, height: r.height, textLength: text.length,
            children: el.childElementCount});
  }

  // --- rule 6: rows-out-of-view (runs before rule 2) ------------------------------------------
  // A grid, listbox or tree body with a fixed or limited height that cuts rows off the bottom
  // of a short list. Measured on ZK 11 Marble: a listbox with height="180px" and 3 rows has a
  // body scrollHeight of 158 against a clientHeight of 125, 2 rows fully inside it, and
  // offsetWidth - clientWidth = 0, because Marble's scrollbars are overlays that only appear
  // on hover. The third payment is simply not on the page, and nothing in the picture says so.
  //
  // Not every cut is a defect: a long list in a fixed-height body is meant to scroll, and the
  // reader sees at once that rows run off the edge. What the reader does NOT see is a list that
  // looks complete -- one, two rows short of it. So the rule fires only for a SHORT cut, and
  // only when no scrollbar is drawn (a classic scrollbar announces the missing rows itself).
  // Two rows is the line: it is the largest cut that still looks like "the list ends here"
  // (the measured case loses one). A longer cut is where a list reads as scrollable, so
  // silence is the under-reporting side this audit is built to err on. Calibrated against the
  // fixtures and showcase pages: the only body that fires is a deliberately cut one.
  //
  // Runs before clipped-text and claims the cut rows' contents: the text of a row that is
  // cut off also measures as clipped, and printing both would report one defect twice.
  const MAX_UNNOTICED_CUT_ROWS = 2;
  const BODY_ROWS = {'z-grid-body': '.z-row', 'z-listbox-body': '.z-listitem',
                     'z-tree-body': '.z-treerow'};
  const bodies = document.querySelectorAll('.z-grid-body, .z-listbox-body, .z-tree-body');
  for (let i = 0; i < bodies.length; i++) {
    const body = bodies[i];
    if (claimed.has(body) || hiddenSomewhere(body)) continue;
    if (body.scrollHeight <= body.clientHeight + 1) continue;
    if (body.offsetWidth - body.clientWidth > 0) continue;       // a scrollbar is drawn
    let rowSelector = '';
    for (const cls in BODY_ROWS) if (body.classList.contains(cls)) rowSelector = BODY_ROWS[cls];
    const rows = Array.prototype.filter.call(body.querySelectorAll(rowSelector), (row) => {
      const r = row.getBoundingClientRect();
      return r.width > 0.5 && r.height > 0.5;
    });
    const viewTop = body.getBoundingClientRect().top + body.clientTop;
    const viewBottom = viewTop + body.clientHeight;
    const inView = rows.filter((row) =>
      row.getBoundingClientRect().bottom <= viewBottom + 1).length;
    const cut = rows.length - inView;
    if (cut < 1 || cut > MAX_UNNOTICED_CUT_ROWS) continue;
    const cutRows = rows.slice(inView);
    record('rows-out-of-view', body,
           inView + ' of ' + rows.length + ' rows in view; no scrollbar drawn',
           {rowsInView: inView, rows: rows.length, scrollHeight: body.scrollHeight,
            clientHeight: body.clientHeight});
    cutRows.forEach((row) => {
      claimed.add(row);
      row.querySelectorAll('*').forEach((inner) => claimed.add(inner));
    });
  }

  // ZK's floating widgets, which sit above the page by design.
  const INTENTIONAL_OVERLAY = '.z-popup, .z-menupopup, .z-notification, .z-errbox, .z-errorbox, ' +
    '.z-tooltip, .z-modal-mask, .z-window-modal, .z-window-popup, .z-window-overlapped, ' +
    '.z-window-highlighted, .z-combobox-popup, .z-bandbox-popup, .z-datebox-popup, ' +
    '.z-timebox-popup, .z-colorbox-popup, .z-dropdown, .z-select-popup';
  // ZK's own message popups (Clients.showNotification, a constraint's error box): their close
  // button and text colours are the theme's, not the page's, so low-contrast and small-target
  // skip them; whether one covers a control is popup-covers' question.
  const STOCK_MESSAGE_CHROME = '.z-notification, .z-errbox, .z-errorbox';

  // --- rule 9: cut-rows (runs before rule 2) -----------------------------------------------------
  // A scroll container -- a grid, listbox or tree body, or any element with overflow auto, scroll
  // or hidden -- whose repeated rows run past its bottom edge while nothing tells the reader
  // there are more: the last visible row is cut part-way, or whole rows are hidden. Marble's
  // scrollbars are hover-only overlays, so the picture of such a container shows no scrollbar at
  // all; a judge reading it sees "4 numbers" where the page holds 8.
  //
  // The one cue that is measured is a drawn scrollbar (offsetWidth > clientWidth), as in
  // rows-out-of-view, which reports a short cut of a mesh body first and so owns it. A sliver of
  // the next row is not counted as a cue: it is the symptom.
  //
  // Only a cut that leaves at least half the rows visible is reported: when most of the list lies
  // below the edge it plainly overflows, the same calibration as rows-out-of-view, which is why
  // the 12-row list in a 3-row box (layout-long-list-scrolls) stays quiet.
  //
  // What a "row" is for a plain element is decided by its children, not guessed from layout:
  // three or more visible children that share a tag and class and stack top to bottom (one
  // wrapper level is looked through, because vlayout and ZK's own wrappers add one). Anything
  // else is a container of unrelated blocks, which below-fold reports.
  const MIN_LIST_ROWS = 3;
  const LIST_SIGNATURE_SHARE = 0.8;
  const MAX_WRAPPER_DEPTH = 2;
  const MAX_HIDDEN_ROW_SHARE = 0.5;
  const MIN_SLIVER_SHARE = 0.02, PERCENT = 100;
  const CLIPS_VERTICALLY = {auto: 1, scroll: 1, hidden: 1, clip: 1};
  const visibleBoxChildren = (el) => Array.prototype.filter.call(el.children, (child) => {
    const r = child.getBoundingClientRect();
    const cs = style(child);
    return r.width > 0.5 && r.height > 0.5 && !!cs && cs.position !== 'absolute' && cs.position !== 'fixed';
  });
  const signatureOf = (el) => el.tagName + '.' + String(el.className).replace(/\bz-[\w-]*(selected|focus|hover)[\w-]*/g, '');
  const stacked = (rows) => rows.every((row, i) =>
    i === 0 || row.getBoundingClientRect().top >= rows[i - 1].getBoundingClientRect().bottom - 1);
  const repeatedRowsOf = (container) => {
    let kids = visibleBoxChildren(container);
    for (let depth = 0; kids.length === 1 && depth < MAX_WRAPPER_DEPTH; depth++) kids = visibleBoxChildren(kids[0]);
    if (kids.length < MIN_LIST_ROWS) return [];
    const counts = {};
    kids.forEach((k) => { const sig = signatureOf(k); counts[sig] = (counts[sig] || 0) + 1; });
    const top = Object.keys(counts).reduce((a, b) => (counts[a] >= counts[b] ? a : b));
    if (counts[top] < kids.length * LIST_SIGNATURE_SHARE) return [];
    const rows = kids.filter((k) => signatureOf(k) === top);
    return (rows.length >= MIN_LIST_ROWS && stacked(rows)) ? rows : [];
  };
  const meshRowsOf = (container) => {
    for (const cls in BODY_ROWS) {
      if (container.classList.contains(cls)) {
        return Array.prototype.filter.call(container.querySelectorAll(BODY_ROWS[cls]), (row) => {
          const r = row.getBoundingClientRect();
          return r.width > 0.5 && r.height > 0.5;
        });
      }
    }
    return null;
  };
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    const cs = style(el);
    if (!cs || !CLIPS_VERTICALLY[cs.overflowY] || claimed.has(el)) continue;
    if (el.scrollHeight <= el.clientHeight + 1 || el.clientHeight <= 0) continue;
    if (el.offsetWidth - el.clientWidth > 0) continue;            // a scrollbar is drawn
    if (hiddenSomewhere(el) || el.closest(INTENTIONAL_OVERLAY)) continue;
    const rows = meshRowsOf(el) || repeatedRowsOf(el);
    if (rows.length < MIN_LIST_ROWS) continue;
    const viewBottom = el.getBoundingClientRect().top + el.clientTop + el.clientHeight;
    const shown = rows.filter((row) => row.getBoundingClientRect().bottom <= viewBottom + 1);
    const hidden = rows.length - shown.length;
    if (hidden === 0 || hidden > rows.length * MAX_HIDDEN_ROW_SHARE) continue;
    const next = rows[shown.length].getBoundingClientRect();
    const sliver = Math.max(0, viewBottom - next.top) / next.height;
    const cutRow = sliver > MIN_SLIVER_SHARE;
    record('cut-rows', el,
           shown.length + ' of ' + rows.length + ' rows visible' +
             (cutRow ? ', row ' + (shown.length + 1) + ' cut at ' + px(sliver * PERCENT) + '%' : ''),
           {rowsVisible: shown.length, rows: rows.length, cutRow: cutRow ? shown.length + 1 : null,
            visibleShare: cutRow ? sliver : 0, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight});
    rows.slice(shown.length).forEach((row) => {
      claimed.add(row);
      row.querySelectorAll('*').forEach((inner) => claimed.add(inner));
    });
  }

  // --- rule 2: clipped-text ----------------------------------------------
  // Measured on the nearest CLIPPING box, not on the text element itself: ZK renders
  // <label> and <a> as display:inline, where clientWidth and scrollWidth are both 0,
  // so the spec's `scrollWidth > clientWidth + 1` can never fire on a clipped brand
  // name (measured: label[value="GovPortal"] at clientWidth 0, rect 90x23). CSS
  // overflow does not apply to inline non-replaced boxes either, so the clipping box
  // always has real scrollWidth/clientWidth numbers — both are carried in `measured`.
  //
  // An isolated render shows a binding's expression where its value would be (launcher 2.2.0+
  // marks the component's root with data-zkpreview-placeholder, one `<property>=<expression>`
  // line each). Cut placeholder text says little about the real value, so such a line is
  // flagged. A marked container also holds static text, so the marker alone is not enough:
  // the cut text must contain one of the marker's expressions.
  const bindingPlaceholder = (el, text) => {
    const host = el.closest('[data-zkpreview-placeholder]');
    if (!host) return false;
    return host.getAttribute('data-zkpreview-placeholder').split('\n').some((line) => {
      const expression = line.slice(line.indexOf('=') + 1).trim();
      return line.indexOf('=') > 0 && expression !== '' && text.indexOf(expression) >= 0;
    });
  };
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (claimed.has(el)) continue;
    const nodes = ownTextNodes(el);
    if (!nodes.length || hiddenSomewhere(el)) continue;
    const clip = clipRegionOf(el);
    if (!clip) continue;
    // A Range measures the text run exactly where it already is — no node inserted,
    // no style written. That is what keeps the audit non-mutating.
    const range = document.createRange();
    range.setStartBefore(nodes[0]);
    range.setEndAfter(nodes[nodes.length - 1]);
    const t = range.getBoundingClientRect();
    if (t.width <= 0.5 && t.height <= 0.5) continue;
    const boxW = clip.right - clip.left, boxH = clip.bottom - clip.top;
    // Edge by edge against the clip rectangle, with a 1px tolerance for sub-pixel text
    // metrics. Position matters as much as size: a run narrower than the box is still cut
    // when it starts inside the padding and ends past the far edge, which is exactly how
    // a listcell truncates its own label. An axis nobody clips stays infinite here, so its
    // two edges evaluate to -Infinity and can never win the `cut` comparison below.
    const past = {left: clip.left - t.left, right: t.right - clip.right,
                  top: clip.top - t.top, bottom: t.bottom - clip.bottom};
    let side = '', cut = 0;
    for (const edge in past) if (past[edge] > cut) { side = edge; cut = past[edge]; }
    if (cut <= 1) continue;
    if (scrolledOut(el, t, side)) continue;
    const vertical = (side === 'top' || side === 'bottom');
    const need = vertical ? t.height : t.width;
    const boxSize = vertical ? boxH : boxW;
    const placeholder = bindingPlaceholder(el, nodes.map((n) => n.data).join(''));
    record('clipped-text', el,
           (need > boxSize + 1
             ? 'text needs ' + px(need) + 'px, box is ' + px(boxSize) + 'px'
             : 'text is ' + px(cut) + 'px past the ' + side + ' edge of the ' +
               px(boxSize) + 'px box') +
             (placeholder ? ' (placeholder text — confirm with --run-controllers)' : ''),
           {axis: vertical ? 'y' : 'x', side: side, cut: cut,
            textWidth: t.width, textHeight: t.height,
            // null, not Infinity, on an axis nobody clips: `measured` is serialised into the
            // --report JSON, and Infinity has no representation there.
            boxWidth: isFinite(boxW) ? boxW : null, boxHeight: isFinite(boxH) ? boxH : null,
            clippers: clip.count,
            clipperScrollWidth: clip.nearest.el.scrollWidth,
            clipperClientWidth: clip.nearest.el.clientWidth,
            bindingPlaceholder: placeholder});
  }

  // --- rule 2b: a cut placeholder -----------------------------------------
  // A placeholder is an attribute, not a text node, so rule 2 never sees it, yet an empty field
  // whose hint is cut leaves the reader half an instruction. The input draws it inside its
  // content box and clips it there. Measured with a canvas in the input's own font, so nothing
  // is inserted into the page; a field holding a value does not draw its placeholder.
  let pen = null;
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (el.tagName !== 'INPUT' || !el.placeholder || el.value || claimed.has(el) ||
        hiddenSomewhere(el)) continue;
    const cs = style(el);
    if (!cs) continue;
    const room = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (room <= 0) continue;
    pen = pen || document.createElement('canvas').getContext('2d');
    pen.font = [cs.fontStyle, cs.fontWeight, cs.fontSize, cs.fontFamily].join(' ');
    const need = pen.measureText(el.placeholder).width;
    if (need <= room + 1) continue;
    record('clipped-text', el,
           'placeholder needs ' + px(need) + 'px, box is ' + px(room) + 'px',
           {axis: 'x', side: 'right', cut: need - room, textWidth: need, boxWidth: room,
            placeholder: el.placeholder});
  }

  // --- rule 3: escapes-parent --------------------------------------------
  // offsetParent skips statically-positioned ancestors, so this rule systematically
  // under-reports rather than over-reports. Under-reporting is the safe direction for
  // a list an agent is told to trust.
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (claimed.has(el) || hiddenSomewhere(el)) continue;
    let op = null;
    try { op = el.offsetParent; } catch (e) { op = null; }
    if (!op || op === document.body || op === document.documentElement) continue;
    const cs = style(op);
    if (!cs || !(HARD[cs.overflowX] || HARD[cs.overflowY])) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0.5 && r.height <= 0.5) continue;
    const box = paddingBox(op, cs);
    const sides = [['left', box.left - r.left], ['right', r.right - box.right],
                   ['top', box.top - r.top], ['bottom', r.bottom - box.bottom]];
    let side = '', over = 0;
    for (let k = 0; k < sides.length; k++) if (sides[k][1] > over) { side = sides[k][0]; over = sides[k][1]; }
    if (over <= 2) continue;
    // The strip that the parent cuts away, and the judgement call this rule turns on: report it
    // only when something is rendered in there. A bare box edge crossing the boundary costs the
    // reader nothing and cannot be fixed by the one move the message invites -- give the parent
    // more room -- because the child's box grows with it and the number never changes. Silence
    // here is the same under-reporting bias the offsetParent walk already accepts.
    const strip = {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
    if (side === 'bottom') strip.top = box.bottom;
    else if (side === 'top') strip.bottom = box.top;
    else if (side === 'right') strip.left = box.right;
    else strip.right = box.left;
    if (!inkInside(el, strip)) continue;
    record('escapes-parent', el,
           'escapes clipping parent ' + locator(op) + ' by ' + px(over) + 'px on the ' + side,
           {side: side, overflow: over, parent: locator(op)});
  }

  // --- rule 12: cell-ellipsis --------------------------------------------
  // A box with `overflow:hidden; text-overflow:ellipsis` (ZK 11's .z-row-content, .z-listcell-content,
  // .z-column-content...) paints "..." just after an inline-level child that runs past its CONTENT
  // box, even by a fraction of a pixel, and draws it in the padding. A textbox, decimalbox or button
  // with hflex="1" rounds to a width a hair wider than the cell's content box, so every such cell
  // shows a stray "..." beside its control while no pixel of the control is cut. escapes-parent
  // compares against the padding box with a 2px tolerance and clipped-text looks at text, so
  // neither sees it. Measured, ZK 11.0.0-Beta: the glyph shows while the child ends inside the
  // padding; a child that reaches the padding box edge hides it under the clip, which is
  // escapes-parent's case. A block child is not on the line the ellipsis belongs to.
  // Remedies, measured on a journal-entry grid: style="max-width:100%" on the child, or a child
  // narrower than the cell, removed every glyph; style="text-overflow:clip" on the row or the grid
  // did nothing (the property is not inherited), only a rule on the cell class itself works.
  const ELLIPSIS_TOLERANCE_PX = 0.05;
  const ELLIPSIS_GLYPH_ROOM_PX = 1;
  const MIN_BOX_PX = 0.5;
  const CELL_ELLIPSIS_REMEDY = 'add style="max-width:100%" to it or make it narrower; ' +
    'style="text-overflow:clip" on the row or grid has no effect (the property is not inherited)';
  const isEllipsisCell = (el) => {
    const cs = style(el);
    return !!cs && cs.textOverflow === 'ellipsis' && !!HARD[cs.overflowX] && !hiddenSomewhere(el);
  };
  const isInlineLevel = (el) => style(el).display.indexOf('inline') === 0;
  const hasVisibleBox = (el) => {
    const r = el.getBoundingClientRect();
    return r.width > MIN_BOX_PX && r.height > MIN_BOX_PX;
  };
  // How far the child's right edge is past the cell's content box, when the glyph Chrome draws
  // after it is visible, else 0.
  const ellipsisOvershoot = (cell, child) => {
    if (claimed.has(child) || !isInlineLevel(child) || !hasVisibleBox(child)) return 0;
    const right = child.getBoundingClientRect().right;
    const glyphRoom = paddingBox(cell, style(cell)).right - right;
    return glyphRoom > ELLIPSIS_GLYPH_ROOM_PX ? right - contentBox(cell, style(cell)).right : 0;
  };
  for (let i = 0; i < all.length; i++) {
    const cell = all[i];
    if (!isEllipsisCell(cell)) continue;
    let widest = null, over = ELLIPSIS_TOLERANCE_PX;
    Array.prototype.forEach.call(cell.children, (child) => {
      const overshoot = ellipsisOvershoot(cell, child);
      if (overshoot > over) { widest = child; over = overshoot; }
    });
    if (!widest) continue;
    record('cell-ellipsis', widest,
           'crosses its cell\'s content box by ' + over.toFixed(1) + 'px, so Chrome draws "\u2026" beside it; ' +
             CELL_ELLIPSIS_REMEDY,
           {overflow: over, cell: locator(cell)});
  }

  // --- rule 13: empty-fill ------------------------------------------------
  // A framed box (a border, or a fill that differs from its parent's) whose content stops far above
  // its bottom edge: a tab panel or grid sized for 15 rows holding 4, a card stretched by a fixed
  // `height` or a `vflex` filling a tall parent. The picture shows a large empty bordered area under
  // the content and the page looks unfinished, which a reviewer of the PNG calls out and the author
  // of the ZUL does not see. "Content" is ink: text, a replaced element (input, img, canvas...), a
  // box that paints and has nothing inside it, or a table row/cell. Only the OUTERMOST framed box is
  // reported, because the tabbox, its panel and the grid in it all share the same empty strip.
  // Left alone: a box that shows an empty-model message (that is EMPTY:'s business), the borderlayout
  // regions (a whole page shorter than the screen is normal), a box with no ink at all (a placeholder
  // is not "short content"), and a box whose content is scrolled past its bottom edge (the gap is then
  // negative by itself).
  const EMPTY_FILL_MIN_PX = 120;
  const EMPTY_FILL_MIN_FRACTION = 0.25;
  const EMPTY_FILL_REMEDY = 'drop the height or vflex so the box sizes to its content, or use vflex="min"; ' +
    'for a list meant to show N rows use rows="N"';
  const EMPTY_FILL_SKIPPED = '.z-borderlayout, .z-north, .z-south, .z-west, .z-east, .z-center, ' +
    '.z-north-body, .z-south-body, .z-west-body, .z-east-body, .z-center-body';
  const EMPTY_BODY = '[class*="-emptybody"]';
  const INK_TAGS = {INPUT: 1, TEXTAREA: 1, SELECT: 1, BUTTON: 1, IMG: 1, CANVAS: 1, SVG: 1, IFRAME: 1,
                    VIDEO: 1, OBJECT: 1, EMBED: 1, TR: 1, TD: 1, TH: 1};
  const isTransparent = (color) => !color || color === 'transparent' || TRANSPARENT.test(color);
  // A table cell is as tall as the tallest cell of its row, so the gap under short text is the
  // neighbour's doing, not a height the author set.
  const isTableCell = (cs) => cs.display.indexOf('table') === 0;
  const PAGE_WIDTH_SLACK_PX = 20;   // a scrollbar or a page margin
  // A fill as wide as the window is the page's own background (a vlayout with vflex="1" and a grey
  // fill), and a page shorter than the screen is normal.
  const spansViewportWidth = (el) => el.getBoundingClientRect().width >= window.innerWidth - PAGE_WIDTH_SLACK_PX;
  const hasBorder = (cs) => ['Top', 'Right', 'Bottom', 'Left'].some((edge) =>
    cs['border' + edge + 'Style'] !== 'none' && parseFloat(cs['border' + edge + 'Width']) > 0);
  const hasFillDistinctFromParent = (el, cs) => {
    const parent = el.parentElement && style(el.parentElement);
    return !isTransparent(cs.backgroundColor) && !(parent && parent.backgroundColor === cs.backgroundColor);
  };
  const isFramed = (el) => {
    const cs = style(el);
    if (!cs || isTableCell(cs) || !paints(el, cs)) return false;
    return hasBorder(cs) || (hasFillDistinctFromParent(el, cs) && !spansViewportWidth(el));
  };
  const hasInkOfItsOwn = (el) => {
    if (INK_TAGS[el.tagName.toUpperCase()]) return true;
    if (ownText(el)) return true;
    return paints(el, style(el)) && !hasBoxInside(el);
  };
  const inkBottomOf = (box) => {
    let bottom = -Infinity;
    const take = (rect) => { if (rect.height > MIN_BOX_PX) bottom = Math.max(bottom, rect.bottom); };
    Array.prototype.forEach.call(box.querySelectorAll('*'), (el) => {
      if (hiddenSomewhere(el) || !hasInkOfItsOwn(el)) return;
      ownTextNodes(el).forEach((node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        take(range.getBoundingClientRect());
      });
      if (!ownText(el)) take(el.getBoundingClientRect());
    });
    return bottom;
  };
  // ZK renders the emptybody element of every grid and listbox and hides it while there are rows.
  const showsEmptyMessage = (box) => Array.prototype.some.call(box.querySelectorAll(EMPTY_BODY),
    (el) => !hiddenSomewhere(el) && hasVisibleBox(el));
  const emptyFillOf = (box) => {
    const rect = box.getBoundingClientRect();
    if (rect.height < EMPTY_FILL_MIN_PX / (1 - EMPTY_FILL_MIN_FRACTION)) return null;
    if (showsEmptyMessage(box)) return null;
    const inkBottom = inkBottomOf(box);
    if (inkBottom === -Infinity) return null;
    const empty = paddingBox(box, style(box)).bottom - inkBottom;
    return empty >= EMPTY_FILL_MIN_PX && empty >= rect.height * EMPTY_FILL_MIN_FRACTION
      ? {empty: empty, height: rect.height} : null;
  };
  const emptyFillBoxes = [];
  for (let i = 0; i < all.length; i++) {
    const box = all[i];
    if (hiddenSomewhere(box) || box.matches(EMPTY_FILL_SKIPPED) || !isFramed(box)) continue;
    if (emptyFillBoxes.some((outer) => outer.contains(box))) continue;
    const fill = emptyFillOf(box);
    if (!fill) continue;
    emptyFillBoxes.push(box);
    record('empty-fill', box,
           'content ends ' + px(fill.empty) + ' px above the bottom of a ' + px(fill.height) + ' px box; ' +
             EMPTY_FILL_REMEDY,
           {emptyPx: fill.empty, heightPx: fill.height});
  }

  // --- rule 5: icon-not-rendered -----------------------------------------
  // A font icon that renders as an empty box, decided by measurement rather than by markup.
  // The mechanism: an icon is a Private Use Area codepoint in ::before, and it only draws if
  // the font stack the browser resolved for that pseudo-element actually reaches the icon
  // webfont. Measured on ZK's four carriers of the SAME class, all four ask for U+F0F3 and
  // only one misses the font:
  //   <span>, <div>, button iconSclass  ->  ::before font-family "ZK85Icons, FontAwesome"
  //   <label>                           ->  ::before font-family "Helvetica Neue", ...
  // The empty box that follows was misdiagnosed three separate ways in the zul-writer
  // evaluation -- built-in font lacks the glyph, webfont 404, and once not noticed at all --
  // and one of those pages shipped with every icon on it blank. None of the three readings is
  // available to a screenshot, which is why this has to be a measurement and not advice.
  //
  // Deliberately framework-agnostic: nothing here knows the name ZK85Icons, or that <label> is
  // the carrier that fails. It asks whether the resolved stack reaches ANY @font-face family,
  // so it holds for Font Awesome, Material Icons or a house icon font equally.
  const webfonts = new Set();
  try {
    // Declared, NOT `status === 'loaded'`. A face is 'unloaded' until something on the page
    // uses it, so a page whose every icon is broken -- exactly the page that shipped -- would
    // present an empty set and silence the rule on the one case it exists for. A declared face
    // whose file 404s is a different defect, and the WARNINGS block reports that one by URL.
    document.fonts.forEach((ff) => {
      const fam = String(ff.family || '').trim().replace(/^['"]|['"]$/g, '').toLowerCase();
      if (fam) webfonts.add(fam);
    });
  } catch (e) { /* no FontFaceSet: leave the set empty and skip below, never guess */ }
  // No webfonts at all means no icon font could be reaching anything, so every PUA glyph
  // would report. Under-reporting is the only safe direction for a rule the agent is told
  // to trust as the browser's own measurement.
  if (webfonts.size) {
    // A single Private Use Area codepoint. Three ranges, because Material Symbols and some
    // house fonts sit in the supplementary planes rather than in U+E000-F8FF.
    const puaGlyph = (raw) => {
      if (!raw) return null;
      const s = String(raw).trim();
      if (s === 'none' || s === 'normal' || s === '""' || s === "''") return null;
      // Only a quoted string is a glyph: counter(), attr() and url() forms are not.
      const m = s.match(/^(?:"([^"]*)"|'([^']*)')$/);
      if (!m) return null;
      const text = m[1] !== undefined ? m[1] : m[2];
      const chars = Array.from(text);
      if (chars.length !== 1) return null;      // an icon is exactly one glyph
      const cp = chars[0].codePointAt(0);
      const pua = (cp >= 0xE000 && cp <= 0xF8FF) ||
                  (cp >= 0xF0000 && cp <= 0xFFFFD) ||
                  (cp >= 0x100000 && cp <= 0x10FFFD);
      return pua ? cp : null;
    };
    // Whether the font that resolved for this pseudo-element actually SUPPLIES the codepoint,
    // decided by rasterising it twice. Checking the declaration instead is not enough, and the
    // tempting version of that check is worse than none:
    //
    //   A page asked for `.z-icon-money-bill-wave` and got an empty box. The resolved stack was
    //   "ZK85Icons, FontAwesome" -- a declared webfont, so a family test passes -- but ZK's base
    //   rule `font: normal normal normal 14px/1 FontAwesome` is a shorthand that resets weight to
    //   400, and ZK declares family FontAwesome at BOTH 900 (fa-solid) and 400 (fa-regular). The
    //   browser selected the regular face, which carries a handful of legacy glyphs and none of
    //   the solid-only ones. Family right, weight right for the face that exists, glyph absent.
    //
    // Comparing the computed weight against the declared weight would report that -- and would
    // also report every correct page that uses a single-weight icon font at another weight, which
    // is most of them: CSS font matching never fails to pick a face, so Material Icons declared
    // at 400 inside a bold heading still renders from the 400 face. That is a false positive on a
    // rule the agent is told to trust, the one direction this rule must not fail in.
    //
    // Coverage is not in `document.fonts` at all, so measure it: rasterise the codepoint with the
    // element's own computed font, rasterise a codepoint no font can supply with the SAME font,
    // and compare the pixels. Identical means the stack drew its "I have no such glyph" mark
    // either way.
    //
    // The comparison has to hold the font constant. Comparing against a different stack
    // (monospace, say) looks equivalent and is not: when no family in a list supplies a
    // character, the mark comes from the FIRST family in that list, so two different lists
    // disagree even when both are missing the glyph -- which reads as "supplied" and silences the
    // rule. Measured: that version stayed silent on the very page this was written for.
    //
    // This also subsumes the original wrong-carrier case -- a <label> whose stack is
    // "Helvetica Neue, ..." has no such glyph either -- so it replaces the family test rather
    // than joining it.
    const PROBE_PX = 32;
    // A permanent noncharacter. Unicode guarantees it will never be assigned, so no font maps it
    // and every stack answers it with the same mark it uses for any glyph it does not have.
    const NO_SUCH_GLYPH = 0x10FFFF;
    const inkCache = new Map();
    let ictx = null;
    try {
      const probe = document.createElement('canvas');
      probe.width = PROBE_PX * 2;
      probe.height = PROBE_PX * 2;
      ictx = probe.getContext('2d', {willReadFrequently: true});
    } catch (e) { ictx = null; }

    const inkOf = (cp, font) => {
      const key = cp + '@' + font;
      if (inkCache.has(key)) return inkCache.get(key);
      ictx.clearRect(0, 0, ictx.canvas.width, ictx.canvas.height);
      ictx.font = font;
      ictx.textBaseline = 'top';
      ictx.fillStyle = '#000';
      ictx.fillText(String.fromCodePoint(cp), 4, 4);
      const data = ictx.getImageData(0, 0, ictx.canvas.width, ictx.canvas.height).data;
      let h = 5381;
      for (let i = 3; i < data.length; i += 4) h = ((h * 33) ^ data[i]) >>> 0;
      inkCache.set(key, h);
      return h;
    };

    const suppliesGlyph = (cp, cs) => {
      // Every failure to measure returns true: no canvas, no stack, a font string the canvas
      // refuses. Silence beats accusing a page on the strength of a broken probe.
      if (!ictx) return true;
      const stack = String(cs.fontFamily || '').trim();
      if (!stack) return true;
      const font = (cs.fontStyle || 'normal') + ' ' + (cs.fontWeight || 'normal') + ' ' +
                   PROBE_PX + 'px ' + stack;
      try {
        return inkOf(cp, font) !== inkOf(NO_SUCH_GLYPH, font);
      } catch (e) { return true; }
    };
    for (let i = 0; i < all.length; i++) {
      const el = all[i];
      if (claimed.has(el) || hiddenSomewhere(el)) continue;
      for (const pseudo of ['::before', '::after']) {
        let cs = null;
        try { cs = getComputedStyle(el, pseudo); } catch (e) { cs = null; }
        if (!cs) continue;
        const cp = puaGlyph(cs.content);
        if (cp === null) continue;
        if (suppliesGlyph(cp, cs)) continue;
        const hex = 'U+' + cp.toString(16).toUpperCase();
        const weight = String(cs.fontWeight || 'normal');
        record('icon-not-rendered', el,
               pseudo + ' glyph ' + hex + ' draws nothing: no font in ' +
                 snip(String(cs.fontFamily || '(none)'), 60) + ' supplies it at weight ' + weight,
               {pseudo: pseudo, codepoint: hex, fontFamily: cs.fontFamily || null,
                fontWeight: weight});
        break;      // one finding per element: both pseudos share the one broken stack
      }
    }
  }

  // --- rule 4: viewport-overflow -----------------------------------------
  // One finding for the whole document, naming the widest element whose right edge
  // passes the viewport — that is the element to fix, and it is what turns "there is a
  // horizontal scrollbar" into an address.
  const de = document.documentElement;
  if (de.scrollWidth > window.innerWidth + 1) {
    let widest = null, widestW = 0;
    for (let i = 0; i < all.length; i++) {
      const el = all[i];
      if (hiddenSomewhere(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.right <= window.innerWidth + 1) continue;
      if (r.width > widestW) { widestW = r.width; widest = el; }
    }
    if (widest) {
      record('viewport-overflow', widest,
             'page scrollWidth ' + de.scrollWidth + ' > viewport ' + window.innerWidth +
               '; widest offender ' + px(widestW) + 'px',
             {scrollWidth: de.scrollWidth, viewportWidth: window.innerWidth, widest: widestW});
    }
  }

  // --- rule 6: low-contrast ----------------------------------------------
  // WCAG 2.x contrast of each visible text run against what is painted behind it. A design
  // judge flagged faint grey values, white-on-amber badges and light hints on half of the
  // evaluation pages, and none of them is visible to the writer reading its own PNG as a
  // defect; a ratio is.
  //
  // Everything this cannot measure is skipped, never guessed: a background-image or gradient
  // between the text and an opaque colour, and any colour that is not plain rgb()/rgba().
  const NORMAL_MIN_RATIO = 4.5, LARGE_MIN_RATIO = 3;
  const LARGE_PX = 24, LARGE_BOLD_PX = 18.66, BOLD_WEIGHT = 700;
  const MAX_CONTRAST_LINES = 8, CONTRAST_EXAMPLES = 3;
  const CANVAS = {r: 255, g: 255, b: 255};
  const NOT_TEXT_TAGS = {SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEMPLATE: 1, OPTION: 1, OPTGROUP: 1};
  const NON_TEXT_INPUTS = {hidden: 1, checkbox: 1, radio: 1, button: 1, submit: 1, reset: 1,
                           image: 1, file: 1, range: 1, color: 1};

  const parseColor = (text) => {
    const m = String(text).match(/^rgba?\(([^)]*)\)$/);
    if (!m) return null;
    const parts = m[1].split(/[\s,\/]+/).filter(Boolean);
    if (parts.length < 3) return null;
    const channels = parts.slice(0, 3).map(Number);
    let a = 1;
    if (parts.length > 3) {
      a = parts[3].slice(-1) === '%' ? parseFloat(parts[3]) / 100 : parseFloat(parts[3]);
    }
    return (channels.concat([a]).some(isNaN)) ? null : {r: channels[0], g: channels[1], b: channels[2], a: a};
  };
  const blend = (top, alpha, under) => ({
    r: top.r * alpha + under.r * (1 - alpha),
    g: top.g * alpha + under.g * (1 - alpha),
    b: top.b * alpha + under.b * (1 - alpha)});
  const luminance = (c) => {
    const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  };
  const contrastRatio = (a, b) => {
    const la = luminance(a), lb = luminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  };
  const hex = (c) => '#' + [c.r, c.g, c.b].map((v) =>
    ('0' + Math.round(v).toString(16)).slice(-2)).join('');

  // An element's opacity fades everything inside it, so a layer's visibility is the product of
  // the opacities from that layer up to the root.
  const opacityCache = new WeakMap();
  const opacityUp = (el) => {
    if (!el || el.nodeType !== 1) return 1;
    if (opacityCache.has(el)) return opacityCache.get(el);
    const cs = style(el);
    const own = cs ? parseFloat(cs.opacity) : 1;
    const v = (isNaN(own) ? 1 : own) * opacityUp(el.parentElement);
    opacityCache.set(el, v);
    return v;
  };
  // The opaque colour showing behind text in `el`, el's own background included; null when a
  // background image sits in the way. Walks up compositing alphas until a layer is opaque.
  const backdropCache = new WeakMap();
  const backdropOf = (el) => {
    if (!el || el.nodeType !== 1) return CANVAS;
    if (backdropCache.has(el)) return backdropCache.get(el);
    const cs = style(el);
    let result = null;
    if (cs && cs.backgroundImage === 'none') {
      const layer = parseColor(cs.backgroundColor);
      if (layer) {
        const alpha = layer.a * opacityUp(el);
        if (alpha >= 1) result = layer;
        else if (alpha <= 0) result = backdropOf(el.parentElement);
        else {
          const under = backdropOf(el.parentElement);
          result = under && blend(layer, alpha, under);
        }
      }
    }
    backdropCache.set(el, result);
    return result;
  };

  // WCAG exempts inactive components. ZK marks its own disabled widgets with a
  // z-<widget>-disabled class, which is why that is read alongside the native states.
  const ZK_DISABLED_CLASS = /(^|\s)z-[\w-]*-disabled(\s|$)/;
  const isInactive = (el) => {
    if (el.closest(':disabled, [aria-disabled="true"]')) return true;
    const label = el.closest('label');
    if (label && label.control && label.control.disabled) return true;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      if (typeof n.className === 'string' && ZK_DISABLED_CLASS.test(n.className)) return true;
    }
    return false;
  };
  // Text as drawn: an element's own text nodes, or the value of a text field. A native
  // ::placeholder is not a text node and an empty field has no value, so neither is measured.
  const textBox = (el) => {
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
      if (NON_TEXT_INPUTS[el.type] || !el.value) return null;
      return el.getBoundingClientRect();
    }
    const nodes = ownTextNodes(el);
    if (!nodes.length) return null;
    const range = document.createRange();
    range.setStartBefore(nodes[0]);
    range.setEndAfter(nodes[nodes.length - 1]);
    return range.getBoundingClientRect();
  };
  const inViewport = (r) => r.width > 0.5 && r.height > 0.5 && r.right > 0 && r.bottom > 0 &&
                            r.left < window.innerWidth && r.top < window.innerHeight;
  const isLargeText = (cs) => {
    const size = parseFloat(cs.fontSize);
    const weight = cs.fontWeight === 'bold' ? BOLD_WEIGHT : parseInt(cs.fontWeight, 10);
    return size >= LARGE_PX || (size >= LARGE_BOLD_PX && weight >= BOLD_WEIGHT);
  };

  const pairs = new Map();
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (NOT_TEXT_TAGS[el.tagName] || hiddenSomewhere(el) || el.closest(STOCK_MESSAGE_CHROME)) continue;
    const box = textBox(el);
    if (!box || !inViewport(box) || isInactive(el)) continue;
    // A binding placeholder is drawn in the launcher's own grey, not the page's colour.
    const drawn = (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')
        ? el.value : ownTextNodes(el).map((n) => n.data).join('');
    if (bindingPlaceholder(el, drawn)) continue;
    const cs = style(el);
    const ink = cs && parseColor(cs.color);
    const back = backdropOf(el);
    if (!ink || !back) continue;
    const alpha = ink.a * opacityUp(el);
    if (alpha <= 0) continue;
    const text = blend(ink, alpha, back);
    const ratio = contrastRatio(text, back);
    if (ratio >= (isLargeText(cs) ? LARGE_MIN_RATIO : NORMAL_MIN_RATIO)) continue;
    const key = hex(text) + ' on ' + hex(back);
    if (!pairs.has(key)) pairs.set(key, {ratio: ratio, elements: []});
    pairs.get(key).elements.push(el);
  }
  const worstFirst = Array.from(pairs.entries()).sort((a, b) =>
    a[1].ratio - b[1].ratio || b[1].elements.length - a[1].elements.length);
  worstFirst.slice(0, MAX_CONTRAST_LINES).forEach((entry) => {
    const colors = entry[0], group = entry[1];
    const locators = [];
    group.elements.forEach((el) => {
      const loc = locator(el);
      if (locators.indexOf(loc) < 0) locators.push(loc);
    });
    const shownRatio = (Math.floor(group.ratio * 10) / 10).toFixed(1);
    const n = group.elements.length;
    record('low-contrast', group.elements[0],
           shownRatio + ':1 — ' + n + (n === 1 ? ' element' : ' elements') +
             ', e.g. ' + locators.slice(0, CONTRAST_EXAMPLES).join(', '),
           {ratio: group.ratio, colors: colors, elements: n}, colors);
  });
  const omitted = worstFirst.slice(MAX_CONTRAST_LINES);
  if (omitted.length) {
    const omittedElements = omitted.reduce((sum, entry) => sum + entry[1].elements.length, 0);
    record('low-contrast', document.body,
           omitted.length + ' more colour pairs below the ones listed (' + omittedElements +
             ' elements)', {pairs: omitted.length, elements: omittedElements}, 'page');
  }

  // --- rule 7: covered-content ---------------------------------------------------------------
  // Text or a control that something else paints on top of: a `position: sticky|fixed|absolute`
  // bar, header or panel with a background whose box lies over an unrelated element. The page
  // renders without error and the picture looks plausible -- the covered words are simply
  // absent from it.
  //
  // Decided by the browser's own hit test rather than by comparing rectangles: a point on the
  // covered element's VISIBLE part is asked `elementFromPoint`, and when the answer is an
  // unrelated element inside a positioned, painted box, that box is the cover. Rectangles alone
  // are wrong in the case this rule most needs to be right about. Measured on a ZK borderlayout
  // whose centre scrolls above an absolutely positioned south bar: the scrolled content's box
  // runs 230px underneath the bar, yet none of it is covered, because the centre clips it first.
  // So the point is taken from the box intersected with every ancestor that clips or scrolls.
  //
  // Silence is preferred to a guess, in the direction every rule here already leans:
  //  - only what is inside the viewport can be hit-tested, so a part scrolled out of it is not
  //    examined (it can still be covered once scrolled to);
  //  - intentional overlays are not covers: popups, menus, tooltips, notifications and error
  //    boxes, windows that float, and the mask and window of a modal -- everything behind a
  //    modal is meant to be covered;
  //  - a cover must paint (a background colour or image, effectively opaque). A transparent
  //    layer hides nothing; and pointer interception alone is not a visual defect.
  const COVER_POSITIONS = {sticky: 1, fixed: 1, absolute: 1};
  const INTERACTIVE = 'button, input:not([type=hidden]), select, textarea, a[href]';
  const OPAQUE_ENOUGH = 0.9;
  const MIN_COVER_PX = 2;
  const MAX_COVERED_PER_COVER = 3;

  // The part of `rect` no ancestor clips or scrolls away, or null when nothing is left.
  const visiblePart = (el, rect) => {
    let left = Math.max(rect.left, 0), top = Math.max(rect.top, 0);
    let right = Math.min(rect.right, window.innerWidth), bottom = Math.min(rect.bottom, window.innerHeight);
    for (let n = el.parentElement; n && n !== document.documentElement; n = n.parentElement) {
      const cs = style(n);
      if (!cs || (cs.overflowX === 'visible' && cs.overflowY === 'visible')) continue;
      const box = paddingBox(n, cs);
      if (cs.overflowX !== 'visible') { left = Math.max(left, box.left); right = Math.min(right, box.right); }
      if (cs.overflowY !== 'visible') { top = Math.max(top, box.top); bottom = Math.min(bottom, box.bottom); }
    }
    return (right - left > 1 && bottom - top > 1) ? {left: left, top: top, right: right, bottom: bottom} : null;
  };
  // Where the element is drawn: one rectangle per line of its own text, or the box of a control.
  const drawnRects = (el) => {
    if (el.matches(INTERACTIVE)) return [el.getBoundingClientRect()];
    const nodes = ownTextNodes(el);
    if (!nodes.length) return [];
    const range = document.createRange();
    range.setStartBefore(nodes[0]);
    range.setEndAfter(nodes[nodes.length - 1]);
    return Array.prototype.slice.call(range.getClientRects());
  };
  const paintsOpaquely = (el) => {
    const cs = style(el);
    if (!cs) return false;
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return true;
    const layer = parseColor(cs.backgroundColor);
    return !!layer && layer.a * opacityUp(el) >= OPAQUE_ENOUGH;
  };
  // The positioned, painted box that `hit` belongs to, or null.
  const coverOf = (hit) => {
    let paintedBelow = false;
    for (let n = hit; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
      paintedBelow = paintedBelow || paintsOpaquely(n);
      const cs = style(n);
      if (cs && COVER_POSITIONS[cs.position]) return paintedBelow ? n : null;
    }
    return null;
  };
  // A component's own chrome (a combobox's input and its drop-down button) is not a cover for
  // the component, so the test is made at the widget level as well as the DOM level.
  const nodeOf = (w) => { try { return w.$n(); } catch (e) { return null; } };
  const related = (a, b) => {
    if (a.contains(b) || b.contains(a)) return true;
    const wa = widgetOf(a), wb = widgetOf(b);
    const na = wa && nodeOf(wa), nb = wb && nodeOf(wb);
    return !!na && !!nb && (na.contains(nb) || nb.contains(na));
  };
  // The centre and the middle of each edge, so a bar that hides half a line, or its end, is
  // found as well as one that hides all of it.
  const SAMPLE_POINTS = [[0.5, 0.5], [0.5, 0.15], [0.5, 0.85], [0.1, 0.5], [0.9, 0.5]];
  const coverAtSamples = (el, part) => {
    for (let i = 0; i < SAMPLE_POINTS.length; i++) {
      const x = part.left + (part.right - part.left) * SAMPLE_POINTS[i][0];
      const y = part.top + (part.bottom - part.top) * SAMPLE_POINTS[i][1];
      const hit = document.elementFromPoint(x, y);
      if (!hit || related(el, hit)) continue;
      const cover = coverOf(hit);
      if (cover && !related(el, cover)) return cover;
    }
    return null;
  };

  const coveredBy = new Map();
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (NOT_TEXT_TAGS[el.tagName] || hiddenSomewhere(el)) continue;
    if (!el.matches(INTERACTIVE) && !ownTextNodes(el).length) continue;
    if (opacityUp(el) < 0.1) continue;
    const rects = drawnRects(el);
    for (let k = 0; k < rects.length; k++) {
      const part = visiblePart(el, rects[k]);
      if (!part) continue;
      const cover = coverAtSamples(el, part);
      if (!cover || cover.closest(INTENTIONAL_OVERLAY)) continue;
      const c = cover.getBoundingClientRect();
      const width = Math.min(part.right, c.right) - Math.max(part.left, c.left);
      const height = Math.min(part.bottom, c.bottom) - Math.max(part.top, c.top);
      if (width < MIN_COVER_PX || height < MIN_COVER_PX) continue;
      if (!coveredBy.has(cover)) coveredBy.set(cover, []);
      coveredBy.get(cover).push({el: el, width: width, height: height});
      break;      // one finding per element, however many of its lines are covered
    }
  }
  coveredBy.forEach((victims, cover) => {
    victims.forEach((victim, index) => {
      if (index >= MAX_COVERED_PER_COVER) return;
      record('covered-content', victim.el,
             'under ' + locator(cover) + ' (' + px(victim.width) + 'x' + px(victim.height) + ' px)',
             {cover: locator(cover), coverPosition: style(cover).position,
              overlapWidth: victim.width, overlapHeight: victim.height});
    });
    if (victims.length > MAX_COVERED_PER_COVER) {
      record('covered-content', cover,
             (victims.length - MAX_COVERED_PER_COVER) + ' more elements covered by it',
             {elements: victims.length}, locator(cover) + ' (cover)');
    }
  });

  // --- rule 8: below-fold ----------------------------------------------------------------------
  // INFORMATIONAL. A titled section that the first screen does not show: its title lies outside
  // what the viewport and every scrolling or clipping ancestor leave visible, or only a sliver of
  // its body does. The PNG of such a page just looks like a page that ends, so the reviewer never
  // learns a section exists. It is a prompt to decide whether that section is key content (then
  // move it up or give it room) and not a defect by itself: a long form legitimately runs below
  // the fold.
  //
  // What counts as a titled section is kept small and decided by the markup, not by guessing at
  // layout: a ZK panel, groupbox or window that has a caption or title, or a heading -- an h1-h6
  // or an element whose own (non-`z-`) style class names a title, heading or section. A heading's
  // body is the siblings that follow it up to the next heading.
  //
  // Only the vertical extent is measured, at scroll position 0, and every ancestor that clips OR
  // scrolls counts, unlike the rules above: a scrolling region is exactly where a section hides.
  // Not measured under --full-page: that capture shows the whole page, so below the viewport is
  // not below what the reader sees (the viewport itself is unchanged, see capture.py).
  const SECTION_BOX = '.z-panel, .z-groupbox, .z-window';
  const SECTION_TITLE = '.z-caption, .z-panel-header, .z-window-header, .z-groupbox-header';
  const HEADING_CLASS = /(^|[-_])(title|heading|section)([-_]|$)/i;
  const NATIVE_HEADING = /^H[1-6]$/;
  const REPEATED_ITEM = 'tr, li, .z-row, .z-listitem, .z-treerow, .z-menuitem';
  const MAX_HEADING_CHARS = 80;
  const MAX_NAME_CHARS = 40;
  const TITLE_SEEN_FRACTION = 0.5;
  const BODY_SEEN_FRACTION = 0.5;
  const BODY_SEEN_ENOUGH_PX = 160;
  const MAX_BELOW_FOLD = 8;

  const isHeading = (el) => {
    if (NOT_TEXT_TAGS[el.tagName]) return false;
    if (el.closest(SECTION_TITLE) || el.closest(REPEATED_ITEM)) return false;
    const text = ownText(el);
    if (!text || text.length > MAX_HEADING_CHARS) return false;
    if (NATIVE_HEADING.test(el.tagName)) return true;
    const classes = typeof el.className === 'string' ? el.className.split(/\s+/) : [];
    return classes.some((c) => c && c.indexOf('z-') !== 0 && HEADING_CLASS.test(c));
  };
  const hasBox = (el) => {
    const rect = el.getBoundingClientRect();
    const cs = style(el);
    return rect.height > 0 && !!cs && cs.position !== 'absolute' && cs.position !== 'fixed';
  };
  const unionRect = (rects) => ({
    left: Math.min(...rects.map((r) => r.left)), right: Math.max(...rects.map((r) => r.right)),
    top: Math.min(...rects.map((r) => r.top)), bottom: Math.max(...rects.map((r) => r.bottom))});
  const seenHeight = (el, rect) => {
    const part = visiblePart(el, rect);
    return part ? part.bottom - part.top : 0;
  };
  // What ends the visible area at the bottom: the viewport, or the scroll container that ends
  // above it (null means the viewport).
  const limitOfBottom = (el) => {
    let limit = window.innerHeight;
    let by = null;
    for (let n = el.parentElement; n && n !== document.documentElement; n = n.parentElement) {
      const cs = style(n);
      if (!cs || cs.overflowY === 'visible') continue;
      const box = paddingBox(n, cs);
      if (box.bottom < limit) { limit = box.bottom; by = n; }
    }
    return by;
  };
  const sectionAt = (el) => {
    if (el.matches(SECTION_BOX)) {
      const titles = Array.prototype.slice.call(el.querySelectorAll(SECTION_TITLE));
      const title = titles.find((t) => t.closest(SECTION_BOX) === el);
      const name = title && title.textContent.replace(/\s+/g, ' ').trim();
      if (!name) return null;
      const widget = widgetOf(el);
      return {el: el, title: title, kind: widget ? zulTag(widget) : 'section', name: name,
              titleRect: title.getBoundingClientRect(), bodyRect: el.getBoundingClientRect()};
    }
    if (!isHeading(el)) return null;
    const rects = [el.getBoundingClientRect()];
    for (let sib = el.nextElementSibling; sib && !isHeading(sib); sib = sib.nextElementSibling) {
      if (hasBox(sib)) rects.push(sib.getBoundingClientRect());
    }
    return {el: el, title: el, kind: 'heading', name: ownText(el),
            titleRect: rects[0], bodyRect: unionRect(rects)};
  };
  const belowFold = (section) => {
    const titleHeight = section.titleRect.height;
    const titleHidden = titleHeight > 0 &&
      seenHeight(section.title, section.titleRect) < titleHeight * TITLE_SEEN_FRACTION;
    const bodyHeight = section.bodyRect.bottom - section.bodyRect.top;
    const bodySeen = seenHeight(section.el, section.bodyRect);
    const bodyMostlyHidden = bodySeen < bodyHeight * BODY_SEEN_FRACTION &&
                             bodySeen < BODY_SEEN_ENOUGH_PX;
    if (!titleHidden && !bodyMostlyHidden) return null;
    const by = limitOfBottom(section.el);
    return {section: section, titleHidden: titleHidden, bodySeen: bodySeen, bodyHeight: bodyHeight, by: by};
  };

  if (!fullPage) {
    const cuts = [];
    for (let i = 0; i < all.length; i++) {
      const el = all[i];
      if (hiddenSomewhere(el) || el.closest(INTENTIONAL_OVERLAY)) continue;
      const section = sectionAt(el);
      const cut = section && belowFold(section);
      // A section inside one already reported is part of that finding.
      if (cut && !cuts.some((c) => c.section.el.contains(el))) cuts.push(cut);
    }
    cuts.slice(0, MAX_BELOW_FOLD).forEach((cut) => {
      const section = cut.section;
      record('below-fold', section.title,
             px(cut.bodySeen) + ' of ' + px(cut.bodyHeight) + ' px visible' +
               (cut.titleHidden ? ', title not visible' : '') +
               ' (' + (cut.by ? 'scroll container ' + locator(cut.by) : 'below the viewport') + ')',
             {seenPx: cut.bodySeen, heightPx: cut.bodyHeight, titleHidden: cut.titleHidden},
             section.kind + ' "' + snip(section.name, MAX_NAME_CHARS) + '"');
    });
    if (cuts.length > MAX_BELOW_FOLD) {
      record('below-fold', document.body,
             (cuts.length - MAX_BELOW_FOLD) + ' more sections below the first screen',
             {sections: cuts.length}, 'page');
    }
  }

  // --- rule 10: small-target -----------------------------------------------------------------
  // An interactive control whose click area is under 24x24 CSS px (WCAG 2.5.8 target size, minimum):
  // a 6px tree arrow or a 16px expand button is hard to hit and sits next to what the finger
  // misses onto. Two kinds of element are a target: a natively interactive one (button, link,
  // input, select, ARIA button/checkbox/tab...), and the root of a `cursor: pointer` region, which
  // is how ZK and an author's stylesheet mark "this is clickable" on a span or an icon.
  //
  // The area is the element's own box, joined with its labels' boxes for a checkbox or radio
  // (a click on the label toggles it). A link or label made of text is a line of text, whose size
  // follows the line height -- WCAG exempts that, and measured on the showcase pages the nav links
  // and breadcrumbs (17-21px tall) were most of the noise. A text <button> or input is not: its
  // height is the author's to give. A child of a pointer region is not a target of its own:
  // the region it sits in answers the same click (an icon inside a clickable row), and a native
  // control nested in another is measured as the outer one. Disabled controls are exempt, as WCAG
  // exempts inactive ones. The page's spacing exception is not applied: the spec's other way out,
  // a 24px circle clear of every other target, would silence the cramped toolbars this exists for.
  const MIN_TARGET_PX = 24;
  const NATIVE_TARGET = 'button, a[href], select, textarea, input:not([type=hidden]), ' +
    '[role=button], [role=checkbox], [role=radio], [role=switch], [role=tab], [role=menuitem], [onclick]';
  const isPointer = (el) => { const cs = style(el); return !!cs && cs.cursor === 'pointer'; };
  const clickAreaOf = (el) => {
    const rects = [el.getBoundingClientRect()];
    // ZK renders empty labels beside a checkbox (one of them at the page origin); only a label
    // with a box of its own is something a click can land on.
    Array.prototype.forEach.call(el.labels || [], (label) => {
      const r = label.getBoundingClientRect();
      if (r.width > 0.5 && r.height > 0.5) rects.push(r);
    });
    return unionRect(rects);
  };
  const isLineOfText = (el) => {
    if (el.matches('button, select, textarea, input:not([type=checkbox]):not([type=radio])')) return false;
    const owners = [el].concat(Array.prototype.slice.call(el.labels || []));
    return owners.some((owner) => owner.textContent.trim().length > 0);
  };
  const isTarget = (el) => {
    if (el.disabled || el.closest('[disabled]') && el.matches('input, button, select, textarea')) return false;
    if (el.matches(NATIVE_TARGET)) return !(el.parentElement && el.parentElement.closest(NATIVE_TARGET));
    return isPointer(el) && !(el.parentElement && isPointer(el.parentElement));
  };
  const smallTargets = [];
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (NOT_TEXT_TAGS[el.tagName] || !isTarget(el) || hiddenSomewhere(el) || opacityUp(el) < 0.1) continue;
    if (el.closest(STOCK_MESSAGE_CHROME)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 0.5 || r.height < 0.5 || !visiblePart(el, r)) continue;
    if (isLineOfText(el)) continue;
    const area = clickAreaOf(el);
    const width = area.right - area.left, height = area.bottom - area.top;
    if (px(width) < MIN_TARGET_PX || px(height) < MIN_TARGET_PX) smallTargets.push({el: el, width: width, height: height});
  }
  smallTargets.forEach((t) => {
    record('small-target', t.el, px(t.width) + 'x' + px(t.height) + ' px click area (minimum ' + MIN_TARGET_PX + 'x' + MIN_TARGET_PX + ')',
           {width: t.width, height: t.height});
  });

  // --- rule 11: flat-buttons ---------------------------------------------------------------------
  // INFORMATIONAL. Two or more buttons of one group that render with the same filled look: the
  // same opaque background colour and the same text colour. A reader of the picture cannot tell
  // the primary action from the secondary one (Back drawn exactly like Next, or like an
  // irreversible "Activate"), which is a hierarchy question for the author, not a defect.
  //
  // A group is the buttons that share a parent WIDGET, so the wrappers ZK puts around each child of
  // an hlayout or toolbar do not split it. Only buttons that carry text and a chromatic fill count:
  // a transparent or white background is the outlined, text or neutral look, which is the remedy,
  // and a row of icon-only buttons is equal in weight on purpose. Measured on the showcase pages,
  // white "Filter"/"Export" and "XPath"/"ID" pairs were all of the noise before the fill had to
  // be coloured. Disabled and hidden buttons are skipped.
  const MIN_FILLED_ALPHA = 0.9;
  const MIN_FILL_SATURATION = 0.25;
  const MIN_FILL_LIGHTNESS = 0.2, MAX_FILL_LIGHTNESS = 0.85;
  const isChromatic = (c) => {
    const hi = Math.max(c.r, c.g, c.b) / 255, lo = Math.min(c.r, c.g, c.b) / 255;
    const lightness = (hi + lo) / 2;
    const saturation = hi === lo ? 0 : (hi - lo) / (1 - Math.abs(2 * lightness - 1));
    return saturation >= MIN_FILL_SATURATION && lightness >= MIN_FILL_LIGHTNESS && lightness <= MAX_FILL_LIGHTNESS;
  };
  const buttonLook = (el) => {
    const cs = style(el);
    const bg = cs && parseColor(cs.backgroundColor);
    if (!bg || bg.a < MIN_FILLED_ALPHA || !isChromatic(bg) || !el.textContent.trim()) return null;
    const fg = parseColor(cs.color);
    return fg ? 'background ' + hex(bg) + ', text ' + hex(fg) : null;
  };
  const groupOf = (el) => {
    const w = widgetOf(el);
    return (w && w.parent && nodeOf(w.parent)) || el.parentElement;
  };
  const buttonGroups = new Map();
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (el.tagName !== 'BUTTON' || el.disabled || hiddenSomewhere(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 0.5 || r.height < 0.5) continue;
    const look = buttonLook(el);
    if (!look) continue;
    const group = groupOf(el);
    if (!buttonGroups.has(group)) buttonGroups.set(group, {});
    const byLook = buttonGroups.get(group);
    (byLook[look] = byLook[look] || []).push(el);
  }
  buttonGroups.forEach((byLook, group) => {
    Object.keys(byLook).forEach((look) => {
      const same = byLook[look];
      if (same.length < 2) return;
      const names = same.map((b) => '"' + snip(b.textContent.trim() || locator(b), 20) + '"').join(', ');
      record('flat-buttons', same[0], same.length + ' buttons look alike (' + look + '): ' + names,
             {buttons: same.length, look: look}, locator(group));
    });
  });

  // --- rule 8, second half: a main action below the fold --------------------------------------
  // INFORMATIONAL, reported as below-fold. A button that looks like the page's main action -- a
  // filled, coloured button, the same test flat-buttons uses -- whose box is not on the first
  // screen: it lies below the viewport, or below the visible area of the scroll container it sits
  // in. A reviewer of the picture sees a form with no way to submit it. Buttons inside a repeated
  // item (a per-row action) are not the page's main action, and a floating window or popup has its
  // own first screen. Reported at scroll position 0 only, so not under --full-page.
  // A button that the bottom edge cuts through -- part of it on screen, part of it not -- is a
  // DEFECT of the same rule (measured.informational is false): the picture shows a half button,
  // which judges score however much of it is on view.
  const MAIN_ACTION_SEEN_FRACTION = 0.5;
  const MAX_MAIN_ACTIONS = 3;
  const CUT_TOLERANCE_PX = 1;
  const isMainActionCandidate = (el) => el.tagName === 'BUTTON' && !el.disabled && !hiddenSomewhere(el) &&
    !!buttonLook(el) && !el.closest(INTENTIONAL_OVERLAY) && !el.closest(REPEATED_ITEM);
  const bottomEdgeOf = (by) => by ? paddingBox(by, style(by)).bottom : window.innerHeight;
  // Only when no such button is on the first screen: a page that shows its main action and keeps a
  // secondary filled button further down (a help or chat button) is a normal long page. Measured on
  // the showcase: without this condition "Live Chat Support" at the foot of app-tracker.zul was reported.
  let hiddenMainActions = [];
  let cutMainActions = [];
  let mainActionVisible = false;
  if (!fullPage) {
    for (let i = 0; i < all.length; i++) {
      const el = all[i];
      if (!isMainActionCandidate(el)) continue;
      const rect = el.getBoundingClientRect();
      if (rect.width < 0.5 || rect.height < 0.5) continue;
      const by = limitOfBottom(el);
      const edge = bottomEdgeOf(by);
      const seen = seenHeight(el, rect);
      if (seen > 0 && rect.top < edge && rect.bottom > edge + CUT_TOLERANCE_PX) {
        cutMainActions.push({el: el, rect: rect, by: by, seen: seen});
      } else if (seen >= rect.height * MAIN_ACTION_SEEN_FRACTION) {
        mainActionVisible = true;
      } else {
        hiddenMainActions.push({el: el, rect: rect, by: by});
      }
    }
  }
  if (mainActionVisible) {
    hiddenMainActions = [];
    cutMainActions = [];
  }
  const nameOfAction = (el) => 'button "' + snip(el.textContent.trim(), MAX_NAME_CHARS) + '"';
  cutMainActions.slice(0, MAX_MAIN_ACTIONS).forEach((action) => {
    record('below-fold', action.el,
           'main action cut by the fold: ' + px(action.seen) + ' of ' + px(action.rect.height) +
             ' px visible' + (action.by ? ' (scroll container ' + locator(action.by) + ')' : ''),
           {cutPx: px(action.rect.height - action.seen), informational: false},
           nameOfAction(action.el));
  });
  hiddenMainActions.slice(0, MAX_MAIN_ACTIONS).forEach((action) => {
    const edge = bottomEdgeOf(action.by);
    const below = action.rect.top - edge;
    record('below-fold', action.el,
           'main action not visible on the first screen (' +
             (below > 0 ? 'starts ' + px(below) + ' px below ' : 'cut off at the bottom of ') +
             (action.by ? 'scroll container ' + locator(action.by) : 'the viewport') + ')',
           {belowPx: below}, nameOfAction(action.el));
  });
  if (hiddenMainActions.length > MAX_MAIN_ACTIONS) {
    record('below-fold', document.body,
           (hiddenMainActions.length - MAX_MAIN_ACTIONS) + ' more main actions below the first screen',
           {actions: hiddenMainActions.length}, 'page');
  }

  // --- rule 12: popup-covers ---------------------------------------------------------------------
  // A notification or a field error popup drawn over a control the user needs next, or over the
  // values they are about to read. ZK opens the popup beside its reference component, so the
  // reference itself is rarely under it; the neighbours are: "Your changes have been saved."
  // anchored to Save and opened to the right lies on Reset, and an error popup beside a Quantity
  // input lies on the Unit Cost input next to it and on the rows below. covered-content leaves
  // these popups out on purpose (they float by design), so without this rule nothing measured them.
  //
  // Same hit test as covered-content: a point on the VISIBLE part of the control is asked
  // `elementFromPoint`, and the control is covered when the answer is inside the popup's card. The
  // card is the popup's content box: the padding ZK leaves for the pointer arrow paints nothing.
  // What is covered is a control (button, input, select, link, a checkbox or radio) or any text
  // (a grid cell, a total under a table, a figure in a label), and only what is in the viewport can
  // be hit-tested. A judge read a toast lying on the totals row as hiding the figures just posted.
  const POPUP = '.z-notification, .z-errorbox';
  const CONTROL = INTERACTIVE + ', .z-checkbox, .z-radio';
  const DATA_ROW = '.z-row, .z-listitem, .z-treerow';
  const COLUMN_HEADER = '.z-column, .z-listheader, .z-treecol';
  const MAX_COVERED_PER_POPUP = 4;
  const POPUP_MIN_OPACITY = 0.1;

  const isCheckboxOrRadioInput = (el) => el.matches('input[type=checkbox], input[type=radio]') &&
    !!el.closest('.z-checkbox, .z-radio');
  // The control or text that is drawn: one rectangle for a control, one per line of text.
  const popupTargetRects = (el) => el.matches(CONTROL) ? [el.getBoundingClientRect()] : drawnRects(el);
  const columnOf = (el) => {
    const cell = el.closest('td');
    const table = cell && cell.closest('.z-grid, .z-listbox, .z-tree');
    const headers = table ? table.querySelectorAll(COLUMN_HEADER) : [];
    const header = cell && headers[cell.cellIndex];
    return header ? snip(header.textContent.trim(), MAX_NAME_CHARS) : '';
  };
  const rowName = (row) => {
    const firstCell = row.querySelector('td');
    const first = firstCell ? snip(firstCell.textContent.trim(), MAX_NAME_CHARS) : '';
    const position = Array.prototype.indexOf.call(row.parentElement.children, row) + 1;
    return first ? 'row "' + first + '"' : 'row ' + position;
  };
  // A control in a data row has no name of its own worth printing (`decimalbox[value="[object
  // Object]"]` three times over), so it is named by where it is: its column and the row's first cell.
  const coveredName = (el) => {
    const row = el.closest(DATA_ROW);
    if (row) {
      const w = widgetOf(el);
      const kind = w ? zulTag(w) : el.tagName.toLowerCase();
      return (el.matches(CONTROL) ? kind : 'cell "' + snip(ownText(el), MAX_NAME_CHARS) + '"') +
             ' in column "' + columnOf(el) + '" of ' + rowName(row);
    }
    const label = el.tagName === 'BUTTON' ? el.textContent.trim() : (el.matches(CONTROL) ? '' : ownText(el));
    const where = locator(el);
    return where + (label && where.indexOf(label) < 0 ? ' "' + snip(label, MAX_NAME_CHARS) + '"' : '');
  };
  const popupName = (popup) => {
    const kind = popup.matches('.z-errorbox') ? 'errorbox' : 'notification';
    return kind + ' "' + snip(popup.textContent.trim(), MAX_NAME_CHARS) + '"';
  };
  const pointInside = (x, y, box) => x >= box.left && x <= box.right && y >= box.top && y <= box.bottom;
  const hitsPopupCard = (part, card, popup) => SAMPLE_POINTS.some((point) => {
    const x = part.left + (part.right - part.left) * point[0];
    const y = part.top + (part.bottom - part.top) * point[1];
    return pointInside(x, y, card) && popup.contains(document.elementFromPoint(x, y));
  });
  // The size of the part of the control the popup's card lies on, or null when it does not.
  const coveredPart = (el, card, popup) => {
    const rects = popupTargetRects(el);
    for (let k = 0; k < rects.length; k++) {
      const part = visiblePart(el, rects[k]);
      if (!part || !hitsPopupCard(part, card, popup)) continue;
      return {width: Math.min(part.right, card.right) - Math.max(part.left, card.left),
              height: Math.min(part.bottom, card.bottom) - Math.max(part.top, card.top)};
    }
    return null;
  };
  const isShown = (el) => !hiddenSomewhere(el) && opacityUp(el) >= POPUP_MIN_OPACITY;
  const popups = Array.prototype.filter.call(document.querySelectorAll(POPUP), isShown);
  const isPopupTarget = (el) => !NOT_TEXT_TAGS[el.tagName] && !el.closest(POPUP) && isShown(el) &&
    (el.matches(CONTROL) ? !isCheckboxOrRadioInput(el) : !!ownText(el) && !el.closest(CONTROL));
  const targets = popups.length ? all.filter(isPopupTarget) : [];
  popups.forEach((popup) => {
    const card = contentBox(popup, style(popup));
    const covered = [];
    targets.forEach((el) => {
      const part = coveredPart(el, card, popup);
      if (part) covered.push({el: el, width: part.width, height: part.height});
    });
    if (!covered.length) return;
    const listed = covered.slice(0, MAX_COVERED_PER_POPUP).map((c) =>
      coveredName(c.el) + ' (' + px(c.width) + 'x' + px(c.height) + ' px)');
    const more = covered.length - listed.length;
    record('popup-covers', popup,
           'covers ' + listed.join(', ') + (more > 0 ? ', and ' + more + ' more' : ''),
           {covered: covered.length, popupWidth: card.right - card.left, popupHeight: card.bottom - card.top},
           popupName(popup));
  });

  // --- rule 14: feedback-far ---------------------------------------------------------------------
  // The text the LAST step made appear, when the user cannot see it or it lies far from where they
  // acted. The step answers "did it work?" only if the answer is where the user is looking, and a
  // PNG of the page after the step hides both failures: a confirmation scrolled off the top of the
  // viewport, and an error a screen away from the field it is about.
  //
  // `feedback` is passed only when steps ran, and the audit then runs twice: with phase 'before',
  // just ahead of the last step, it stashes what the page shows (the findings of that run are
  // discarded; the whole audit takes ~25 ms); with phase 'after', once the step has settled, it
  // compares and reports.
  //
  // A message is a text that is NEW after the step: a node that was not on the page or whose text
  // changed, and of which the page shows more than before once every number is masked. Masking is
  // what tells a message from a recalculated figure (`Total 344.05` -> `Total 350.00` is the same
  // text; `Quantity must be greater than 0.` is not on the page before it appears). Not messages:
  // a value the steps typed or chose, text in a data row or a control (rows grow, buttons relabel),
  // in a window title, in a floating popup (popup-covers measures those) or in a window the step
  // opened, and more than FEEDBACK_MAX_NEW_TEXTS new texts at once, which is a new screen (a tab, a
  // drill-down) and not a message.
  //
  // FEEDBACK_FAR_PX is the gap between the text and the control acted on, on the larger axis.
  // Measured on real pages: text that belongs to the action sat 14, 27 and 109 px from the control
  // (an error beside Submit, a tab panel's first line, a left-aligned line under a right-hand tab);
  // the texts judges called far sat 304 and 307 px away. 200 px lies between with room on both sides.
  const FEEDBACK_STASH = '__zulFeedbackBefore';
  const FEEDBACK_FAR_PX = 200;
  const FEEDBACK_MAX_NEW_TEXTS = 3;
  const CLICKABLE_PARTS = CONTROL + ', [role=button], [role=tab], [role=menuitem], .z-tab, .z-menu, ' +
    '.z-menuitem, .z-toolbarbutton';
  const FLOATING_POPUPS = POPUP + ', .z-popup, .z-menupopup, .z-tooltip, .z-dropdown, ' +
    '[class*="-popup"]';
  const NOT_A_MESSAGE = FLOATING_POPUPS + ', ' + CLICKABLE_PARTS + ', ' + DATA_ROW + ', ' +
    SECTION_TITLE;
  const maskNumbers = (text) => text.replace(/\d+([.,]\d+)*/g, '#');
  const hasLetter = (text) => /[A-Za-zÀ-￿]/.test(text);
  const keyOf = (el) => maskNumbers(ownText(el));
  const shownTexts = () => all.filter((el) => !NOT_TEXT_TAGS[el.tagName] &&
    !hiddenSomewhere(el) && opacityUp(el) >= POPUP_MIN_OPACITY && hasLetter(ownText(el)));
  const countByKey = (texts) => texts.reduce((counts, el) => {
    counts[keyOf(el)] = (counts[keyOf(el)] || 0) + 1;
    return counts;
  }, {});
  const unionOf = (rects) => ({
    left: Math.min.apply(null, rects.map((r) => r.left)),
    right: Math.max.apply(null, rects.map((r) => r.right)),
    top: Math.min.apply(null, rects.map((r) => r.top)),
    bottom: Math.max.apply(null, rects.map((r) => r.bottom))});
  const gapBetween = (a, b) => ({
    dx: Math.max(0, a.left - b.right, b.left - a.right),
    dy: Math.max(0, a.top - b.bottom, b.top - a.bottom)});
  // "331 px left of and 180 px above", the larger distance first.
  const directionFrom = (message, target, gap) => [
    {px: gap.dx, where: message.right <= target.left ? 'left of' : 'right of'},
    {px: gap.dy, where: message.bottom <= target.top ? 'above' : 'below'}]
    .filter((side) => side.px >= 1).sort((a, b) => b.px - a.px)
    .map((side) => px(side.px) + ' px ' + side.where).join(' and ');
  const textName = (el) => {
    const widget = widgetOf(el);
    return (widget ? zulTag(widget) : el.tagName.toLowerCase()) + ' "' +
      snip(ownText(el), MAX_NAME_CHARS) + '"';
  };
  // Where the text was lost to, when no part of it can be seen: the viewport side it lies past (and
  // by how much), else the scrolling or clipping container that hides it. Null when it is in view.
  const lostFromView = (el, rect) => {
    if (visiblePart(el, rect)) return null;
    const past = [
      {px: -rect.bottom, where: 'above the viewport'},
      {px: rect.top - window.innerHeight, where: 'below the viewport'},
      {px: -rect.right, where: 'left of the viewport'},
      {px: rect.left - window.innerWidth, where: 'right of the viewport'}]
      .filter((side) => side.px >= 0).sort((a, b) => b.px - a.px);
    return past[0] || {px: 0, where: 'scrolled out of its container'};
  };
  const stashBeforeStep = (targetMark) => {
    const target = document.querySelector('[data-preview-click="' + targetMark + '"]');
    const texts = shownTexts();
    window[FEEDBACK_STASH] = {
      counts: countByKey(texts),
      keys: new WeakMap(texts.map((el) => [el, keyOf(el)])),
      windows: new WeakSet(Array.prototype.filter.call(document.querySelectorAll('.z-window'), isShown)),
      target: target,
      targetName: target ? coveredName(target) : null};
  };
  // The texts that are new after the step, per masked text no more than the page shows extra of it.
  const newTexts = (before, echoed) => {
    const now = shownTexts();
    const nowCounts = countByKey(now);
    const inWindowTheStepOpened = (el) => {
      const win = el.closest('.z-window');
      return !!win && !before.windows.has(win);
    };
    const isNew = (el) => before.keys.get(el) !== keyOf(el) && !el.closest(NOT_A_MESSAGE) &&
      echoed.indexOf(ownText(el)) < 0 && !inWindowTheStepOpened(el);
    return Object.keys(nowCounts).reduce((fresh, key) => {
      const added = nowCounts[key] - (before.counts[key] || 0);
      const sameKey = added > 0 ? now.filter((el) => keyOf(el) === key && isNew(el)) : [];
      return fresh.concat(sameKey.slice(-added));
    }, []);
  };
  // The control's box now; null when the step removed or hid it (a dialog's Save that closed),
  // because there is then nowhere to measure from.
  const targetRectNow = (target) => (!target.isConnected || hiddenSomewhere(target))
    ? null : target.getBoundingClientRect();
  // detail and measured of the finding for one new text, or null when it is where it should be.
  const feedbackProblem = (el, before, step, targetRect) => {
    const rects = drawnRects(el).filter((r) => r.width > 0 && r.height > 0);
    if (!rects.length) return null;
    const rect = unionOf(rects);
    const lost = lostFromView(el, rect);
    if (lost) {
      return {detail: 'not visible: ' + (lost.px ? px(lost.px) + ' px ' : '') + lost.where +
                ', after acting on ' + before.targetName + ' (' + step + ')',
              measured: {kind: 'out-of-view', informational: false}};
    }
    if (!targetRect) return null;
    const gap = gapBetween(rect, targetRect);
    const away = px(Math.max(gap.dx, gap.dy));
    if (away <= FEEDBACK_FAR_PX) return null;
    return {detail: 'appeared ' + directionFrom(rect, targetRect, gap) + ' ' + before.targetName +
              ' (' + step + ')',
            measured: {kind: 'far', awayPx: away, informational: true}};
  };

  if (feedback && feedback.phase === 'before') stashBeforeStep(feedback.targetMark);
  const stashed = window[FEEDBACK_STASH];
  if (feedback && feedback.phase === 'after' && stashed && stashed.target) {
    const targetRect = targetRectNow(stashed.target);
    const fresh = newTexts(stashed, feedback.echoed);
    (fresh.length <= FEEDBACK_MAX_NEW_TEXTS ? fresh : []).forEach((el) => {
      const problem = feedbackProblem(el, stashed, feedback.step, targetRect);
      if (problem) record('feedback-far', el, problem.detail, problem.measured, textName(el));
    });
  }

  // --- rule 15: click-blocked --------------------------------------------------------------------
  // A control whose centre another element lies on, so a click where the user aims lands on that
  // element instead. Nothing has to paint for this: a transparent container stacked above a button
  // takes its click as surely as a toolbar does, and the picture shows the button untouched. Seen
  // on an org chart whose expand/collapse buttons hung half over the bottom edge of each card
  // (`position: absolute; bottom: -12px`): the next level's container came later in the page and
  // lay on the lower half, so on 3 of 4 buttons the centre answered the container and a click did
  // nothing. small-target and covered-content were silent; the icon had no text for popup-covers.
  //
  // The targets are small-target's: native controls and the roots of `cursor: pointer` regions,
  // enabled and on screen. One point is asked, the centre of the visible part, as that is where a
  // user clicks. Not blocked: an answer inside the control, its widget or its label; an
  // intentional overlay (a popup, a notification, a modal's mask: popup-covers and the modal own
  // those); and a control covered-content already reported.
  const MAX_BLOCKED_PER_BLOCKER = 3;
  const reportedCovered = new Set();
  coveredBy.forEach((victims) => victims.forEach((v) => reportedCovered.add(v.el)));
  // The outermost element around `hit` that does not hold `el`: the container that lies on it.
  const blockerOf = (hit, el) => {
    let n = hit;
    while (n.parentElement && n.parentElement !== document.body && !n.parentElement.contains(el)) n = n.parentElement;
    return n;
  };
  const ownsHit = (el, hit) => related(el, hit) ||
    Array.prototype.some.call(el.labels || [], (label) => label.contains(hit));
  const blockedBy = new Map();
  for (let i = 0; i < all.length; i++) {
    const el = all[i];
    if (NOT_TEXT_TAGS[el.tagName] || !isTarget(el) || reportedCovered.has(el)) continue;
    if (hiddenSomewhere(el) || opacityUp(el) < 0.1) continue;
    const r = el.getBoundingClientRect();
    const part = r.width >= 0.5 && r.height >= 0.5 ? visiblePart(el, r) : null;
    if (!part) continue;
    const hit = document.elementFromPoint((part.left + part.right) / 2, (part.top + part.bottom) / 2);
    if (!hit || ownsHit(el, hit) || hit.closest(INTENTIONAL_OVERLAY)) continue;
    const blocker = blockerOf(hit, el);
    if (!blockedBy.has(blocker)) blockedBy.set(blocker, []);
    blockedBy.get(blocker).push(el);
  }
  blockedBy.forEach((controls, blocker) => {
    controls.forEach((el, index) => {
      if (index >= MAX_BLOCKED_PER_BLOCKER) return;
      record('click-blocked', el, 'its centre is under ' + locator(blocker) + ', which takes the click',
             {blocker: locator(blocker)});
    });
    if (controls.length > MAX_BLOCKED_PER_BLOCKER) {
      record('click-blocked', blocker,
             (controls.length - MAX_BLOCKED_PER_BLOCKER) + ' more controls whose centre it lies on',
             {controls: controls.length}, locator(blocker) + ' (blocker)');
    }
  });

  return {total: total, findings: findings,
          viewport: {w: window.innerWidth, h: window.innerHeight}};
}