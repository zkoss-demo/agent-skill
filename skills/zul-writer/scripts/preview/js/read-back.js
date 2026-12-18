// What a typed field holds once its step has settled: the text in its <input>, and the message of
// the error box ZK shows beside it when it rejected the value. `mark` is the data-preview-click
// value locate.js put on the node the step typed into.
({mark}) => {
  const FIELDS = 'input, textarea, select';
  const inputOf = (node) => (node.matches(FIELDS) ? node : node.querySelector(FIELDS));
  const textOf = (input) => (input.tagName === 'SELECT'
      ? (input.selectedOptions[0] ? input.selectedOptions[0].text : '') : input.value);
  const widgetName = (node) => {
    const widget = window.zk && zk.Widget ? zk.Widget.$(node) : null;
    return widget ? widget.widgetName : null;
  };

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
  return input ? {value: textOf(input), rejected: errorMessageOf(input),
      showsChoice: widgetName(input) !== 'bandbox'} : null;
}
