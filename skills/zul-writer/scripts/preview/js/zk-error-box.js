() => {
  const out = [];
  document.querySelectorAll('div.z-error > .messagecontent > .messages').forEach((box) => {
    // _Erbx builds the FIRST message as the direct text of .messages and appends each
    // further one as an element child - div.message, or div.newmessage while the
    // slideDown is still in flight (index.src.js:36532-36537). Hence the two reads:
    // box.textContent alone would glue every message into one string.
    const first = Array.prototype.filter.call(box.childNodes, (n) => n.nodeType === 3)
                       .map((n) => n.textContent).join('').trim();
    if (first) out.push(first);
    Array.prototype.forEach.call(box.children, (child) => {
      const text = (child.textContent || '').trim();
      if (text) out.push(text);
    });
  });
  return out;
}