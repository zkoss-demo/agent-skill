(groups) => {
  const zk = window.zk;
  const text = document.body ? (document.body.textContent || '') : '';
  const byId = {};
  const els = document.querySelectorAll('body *');
  for (let i = 0; i < els.length; i++) {
    const el = els[i];
    let w = null;
    try { w = (zk && zk.Widget && zk.Widget.$) ? zk.Widget.$(el) : null; } catch (e) { w = null; }
    if (!w || !w.id) continue;
    try { if (w.$n() !== el) continue; } catch (e) { continue; }
    if (!(w.id in byId)) byId[w.id] = true;
  }
  return groups.map((g) => ({
    anyPresent: g.texts.some((t) => text.indexOf(t) !== -1),
    inDom: g.id ? (g.id in byId) : false,
  }));
}