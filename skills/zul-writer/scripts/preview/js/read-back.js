// What a typed field holds once its step has settled: the text in its <input>, and the message of
// the error box ZK shows beside it when it rejected the value. `mark` is the data-preview-click
// value locate.js put on the node the step typed into.
({mark}) => {
  const inputOf = (node) => (node.matches('input, textarea') ? node : node.querySelector('input, textarea'));

  const errorMessageOf = (input) => {
    const widget = window.zk && zk.Widget ? zk.Widget.$(input) : null;
    const errorBox = widget && widget._errbox && widget._errbox.$n ? widget._errbox.$n() : null;
    if (!errorBox) {
      return null;
    }
    const content = errorBox.querySelector('[class*="content"]') || errorBox;
    return (content.textContent || '').trim() || null;
  };

  const node = document.querySelector('[data-preview-click="' + mark + '"]');
  const input = node && inputOf(node);
  return input ? {value: input.value, rejected: errorMessageOf(input)} : null;
}
