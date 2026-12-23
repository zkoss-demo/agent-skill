"""Find and drive ZK widgets by what a user sees: label text, header text, button text.

Shared by the per-scenario functional scripts of the with/without-skill
comparison. Nothing here knows ids or the delivery's source: a widget that
cannot be found by its visible label makes the item "untestable".
"""
import re
import time

VIEWPORT = {"width": 1366, "height": 768}


class Untestable(Exception):
    """The script could not find or drive what the item needs."""


def norm(s):
    return re.sub(r"[\s*:：]+", " ", s or "").strip().lower()


def words(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def has_words(text, name):
    """True when the words of name appear, in order and whole, in text: "document no" is in "Payment Document No."."""
    return f" {words(name)} " in f" {words(text)} "


def number(s):
    # Pages write a negative with the typographic minus (U+2212); dashes stay separators.
    t = re.sub("[\u2212\ufe63\uff0d]", "-", (s or "").replace(" ", ""))
    m = re.search(r"-?[\d,]*\.?\d+", t)
    if not m:
        raise Untestable(f"no number in {s!r}")
    return float(m.group(0).replace(",", ""))


def wait_still(page, timeout=2000):
    """Wait for running animations (jQuery's and CSS) to end, so a screenshot shows a popup at full opacity, not mid-fade."""
    try:
        page.wait_for_function("""() => (!window.jq || !jq.timers || !jq.timers.length) &&
            document.getAnimations().every(a => a.playState !== 'running' ||
                                               a.effect.getComputedTiming().iterations === Infinity)""",
                               timeout=timeout)
    except Exception:
        pass


def settle(page, ms=400):
    """Wait for ZK's AU round trip to finish."""
    try:
        page.wait_for_function("() => !window.zAu || !zAu.processing()", timeout=5000)
    except Exception:
        pass
    page.wait_for_timeout(ms)


def click_choice(target):
    """Click a checkbox or radio where a user would: its text or its box, never the middle of its wrapper.

    A wrapper stretched by hflex is mostly empty space, and a click there toggles nothing.
    target is a Locator or an ElementHandle of the wrapper (.z-checkbox, .z-radio, label) or of the input.
    """
    handle = target.element_handle() if hasattr(target, "element_handle") else target
    if handle.evaluate("e => e.tagName === 'INPUT'"):
        handle.evaluate("e => e.click()")
        return
    for inner in handle.query_selector_all("label"):
        if inner.is_visible() and inner.inner_text().strip():
            inner.click()
            return
    inner = handle.query_selector("input")
    if inner:
        inner.evaluate("e => e.click()")  # ZK 11 draws its box or switch over the input, which takes no pointer click
    else:
        handle.click()

_FIND = r"""
([label, kind]) => {
  const norm = s => (s || '').replace(/[\s*:：]+/g, ' ').trim().toLowerCase();
  const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const want = norm(label);
  const all = [...document.querySelectorAll('span,label,div,td,th')].filter(vis);
  const leaf = (e, ok) => ok(norm(e.innerText)) && ![...e.children].some(c => ok(norm(c.innerText)));
  // Exact label first; then a label with a short suffix, e.g. "Total Lines (EUR)";
  // then one that holds the label's words among a few others, e.g. "Payment Document No".
  const words = s => (s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const hasWords = t => (' ' + words(t) + ' ').includes(' ' + words(want) + ' ');
  let cands = all.filter(e => leaf(e, t => t === want));
  if (!cands.length) cands = all.filter(e => leaf(e, t => t.startsWith(want + ' ') && t.length <= want.length + 12));
  if (!cands.length) cands = all.filter(e => leaf(e, t => hasWords(t) && words(t).split(' ').length <= words(want).split(' ').length + 3));
  for (const lab of cands) {
    let anc = lab;
    for (let i = 0; i < 6 && anc; i++, anc = anc.parentElement) {
      const after = [...anc.querySelectorAll(kind === 'input' ? 'input,select,textarea' : 'span,div,input')]
        .filter(e => vis(e) && !lab.contains(e) && (lab.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING));
      const hit = kind === 'input' ? after[0]
        : after.find(e => (e.tagName === 'INPUT' ? e.value : (e.children.length ? '' : e.innerText)).trim()
                          && norm(e.tagName === 'INPUT' ? e.value : e.innerText) !== '');
      if (hit) {
        hit.setAttribute('data-ab', label);
        return true;
      }
    }
  }
  return false;
}
"""


def field(page, label):
    """The input that follows a visible label."""
    if not page.evaluate(_FIND, [label, "input"]):
        raise Untestable(f"no input after label {label!r}")
    h = page.locator(f'[data-ab="{label}"]').first.element_handle()
    page.evaluate("e => e.removeAttribute('data-ab')", h)
    return h


def value_after(page, label):
    """The first visible text or input value after a visible label."""
    if not page.evaluate(_FIND, [label, "value"]):
        raise Untestable(f"no value after label {label!r}")
    h = page.locator(f'[data-ab="{label}"]').first.element_handle()
    page.evaluate("e => e.removeAttribute('data-ab')", h)
    return h


def read(handle):
    return handle.evaluate("e => e.tagName === 'INPUT' || e.tagName === 'TEXTAREA' ? e.value : "
                           "e.tagName === 'SELECT' ? e.options[e.selectedIndex]?.text || '' : e.innerText").strip()


def editable(handle):
    return handle.evaluate("e => (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA' || e.tagName === 'SELECT')"
                           " && !e.disabled && !e.readOnly && !e.closest('.z-combobox-disabled,.z-datebox-disabled')")


def can_open_dropdown(handle):
    """Whether a combobox/select still opens. A disabled one does not; nor does a readonly ZK combobox
    whose button is hidden, which is how a page can lock it without the greyed disabled look --
    so a ZK dropdown is tried: click its button (or its input when the button is hidden) and look
    for its popup."""
    if handle.evaluate("e => e.tagName === 'SELECT'"):
        return handle.evaluate("e => !e.disabled")
    if handle.evaluate("e => e.disabled || !!e.closest('[class*=-disabled]')"):
        return False
    page = handle.owner_frame().page
    btn = handle.evaluate_handle("e => { const w = e.closest('.z-combobox,.z-bandbox'); "
                                 "return w && w.querySelector('.z-combobox-button,.z-bandbox-button'); }")
    btn = btn.as_element()
    if btn is None and not handle.evaluate("e => !!e.closest('.z-combobox,.z-bandbox')"):
        return True
    try:
        (btn if btn is not None and btn.is_visible() else handle).click(timeout=2000)
    except Exception:
        return False
    page.wait_for_timeout(400)
    shown = page.evaluate("() => [...document.querySelectorAll('.z-combobox-popup,.z-bandbox-popup')]"
                          ".some(p => p.offsetWidth && getComputedStyle(p).display !== 'none' "
                          "&& getComputedStyle(p).visibility !== 'hidden')")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    return shown


def pick(page, handle, index):
    """Choose the index-th option of a ZK combobox, select-mold listbox or native select."""
    tag = handle.evaluate("e => e.tagName")
    if tag == "SELECT":
        skip = handle.evaluate("e => e.options[0] && !e.options[0].value && /select|choose|--/i.test(e.options[0].text) ? 1 : 0")
        count = handle.evaluate("e => e.options.length") - skip
        if count <= index:  # select_option would wait for the missing option until it times out
            raise Untestable(f"dropdown has {count} items, need {index + 1}")
        handle.select_option(index=index + skip)
        settle(page)
        return
    btn = handle.evaluate_handle("e => e.parentElement.querySelector('[class$=-button]')").as_element()
    if not btn:
        raise Untestable("dropdown has no button")
    btn.click()
    settle(page, 300)
    items = page.locator(".z-combobox-popup:visible .z-comboitem, .z-bandbox-popup:visible .z-listitem")
    if items.count() <= index:
        btn.click()  # close the popup, or the next pick toggles it shut instead of open
        settle(page, 300)
        raise Untestable(f"dropdown has {items.count()} items, need {index + 1}")
    items.nth(index).click()
    settle(page)


def type_into(page, handle, text):
    """Type like a user and leave the field, then wait for the server's answer."""
    handle.click(click_count=3)
    handle.press("ControlOrMeta+a")
    handle.press("Backspace")
    handle.type(str(text), delay=30)
    # Leaving the field within a few ms of clicking into it (clearing types nothing) can make
    # ZK miss the edit and send no onChange; no person is that fast, so pause like one.
    page.wait_for_timeout(150)
    try:
        with page.expect_response(lambda r: "/zkau" in r.url, timeout=3000):
            handle.press("Tab")
    except Exception:  # rejected on the client: no request is sent
        pass
    settle(page, 500)


def set_value(page, get_handle, text, tries=3):
    """Type into an input found afresh each try, until it holds the text.

    A grid row can be re-rendered by the server while the script types, which
    silently drops the value; reading it back and retrying keeps that from
    looking like a defect of the delivery.
    """
    for _ in range(tries):
        type_into(page, get_handle(), text)
        try:
            if number(read(get_handle())) == number(str(text)):
                return
        except Untestable:
            pass
    raise Untestable(f"could not enter {text!r}")


def button(page, pattern):
    loc = page.locator(".z-button, button, .z-toolbarbutton, a.z-a").filter(has_text=re.compile(pattern, re.I))
    loc = loc.locator("visible=true")
    if loc.count() == 0:
        raise Untestable(f"no button matching {pattern!r}")
    return loc.first


def button_enabled(loc):
    return loc.evaluate("e => !e.disabled && !e.closest('[class*=-disabled]') && !/disd|disabled/.test(e.className)")


def page_text(page):
    return page.evaluate("() => document.body.innerText")


def feedback_after(page, before_text):
    """Text the page showed after an action: a message box, notification, error box or new inline text.
    A ZK server-error box is not the page's own feedback, so it yields "" (callers count it as an error)."""
    settle(page, 300)
    boxes = page.locator(".z-messagebox-window:visible, .z-window-modal:visible, .z-notification:visible, "
                         ".z-errorbox:visible, .z-errbox:visible")
    for _ in range(10):  # client-side constraint boxes and notifications appear a little later
        if zk_error_texts(page):
            return ""
        if boxes.count():
            return boxes.first.inner_text().strip() or "(message box)"
        new = set(page_text(page).splitlines()) - set(before_text.splitlines())
        new = [s.strip() for s in new if len(s.strip()) > 8 and not re.fullmatch(r"[\d.,\s-]+", s.strip())]
        if new:
            return " | ".join(new)
        page.wait_for_timeout(200)
    return ""


def dismiss(page):
    for sel in (".z-messagebox-window:visible .z-button", ".z-window-modal:visible .z-window-close",
                ".z-notification:visible .z-notification-close"):
        loc = page.locator(sel)
        if loc.count():
            loc.first.click()
            settle(page)
            return


def confirm(page, words="yes|ok|confirm"):
    """Click the button that confirms an action just started, if a confirmation is showing.

    A message box or modal window is searched first, for a button matching `words`. A page may
    instead draw its confirmation in the row or in a bar ("Yes, remove"), so without a dialog the
    first visible button whose text starts with yes, ok or confirm is clicked."""
    yes = page.locator(".z-messagebox-window:visible .z-button, .z-window-modal:visible .z-button") \
        .filter(has_text=re.compile(words, re.I))
    if not yes.count():
        yes = page.locator(".z-button:visible, button:visible") \
            .filter(has_text=re.compile(r"^\s*(yes|ok|confirm)\b", re.I))
    if yes.count():
        yes.first.click()
        settle(page)


class Grid:
    """A grid or listbox found by one of its header texts."""

    def __init__(self, page, header):
        self.page = page
        ok = page.evaluate(r"""h => {
          const words = s => (s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
          const heads = [...document.querySelectorAll('.z-column,.z-listheader,th')]
            .filter(e => (' ' + words(e.innerText) + ' ').includes(' ' + words(h) + ' '))
            .sort((a, b) => words(a.innerText).length - words(b.innerText).length);  // the closest header wins
          const th = heads[0];
          const g = th && th.closest('.z-grid,.z-listbox');
          if (!g) return false;
          document.querySelectorAll('[data-ab-grid]').forEach(e => e.removeAttribute('data-ab-grid'));
          g.setAttribute('data-ab-grid', '1');
          return true;
        }""", header)
        if not ok:
            raise Untestable(f"no grid with header {header!r}")
        self.root = page.locator('[data-ab-grid="1"]')
        self.headers = [norm(t).rstrip(".") for t in
                        self.root.locator(".z-column, .z-listheader").all_inner_texts()]

    def col(self, header):
        # A header that is the name wins, then one that starts with it, then one that holds its words.
        h = norm(header).rstrip(".")
        for matches in (lambda t: t == h, lambda t: t.startswith(h), lambda t: has_words(t, h)):
            for i, t in enumerate(self.headers):
                if matches(t):
                    return i
        raise Untestable(f"no column {header!r} in {self.headers}")

    def rows(self):
        return self.root.locator(".z-row:visible, .z-listitem:visible").all()

    def cell(self, row, header):
        return row.locator(":scope > td").nth(self.col(header))

    def cell_text(self, row, header):
        c = self.cell(row, header)
        inp = c.locator("input")
        return (inp.first.input_value() if inp.count() else c.inner_text()).strip()

    def cell_input(self, row, header):
        inp = self.cell(row, header).locator("input, select")
        if not inp.count():
            raise Untestable(f"column {header!r} has no input")
        return inp.first.element_handle()


# ZK's binding and EL errors name no exception and carry no stack trace. They are caught by the
# source location ZK appends ("loadExpr is null for component <Label z_zj>, attr value at
# [file:/.../page.zul, line:124]") or by the expression they quote ("Failed to parse the expression
# [${\'amountChanged\'}]"), which a page's own message never contains.
EXCEPTION_RE = re.compile(r"cannot be cast|Exception\b|NullPointer|No such property|Property .* not found"
                          r"|\bat [\w.$]+\(|for component <\w+ [\w$]+>|\[file:[^\]]*line:\s*\d+\]"
                          r"|Failed to parse the expression|\$\{[^}]*\}", re.I)


def zk_error_texts(page):
    """ZK error boxes on the page: client error boxes, and the error-icon message box ZK shows for an
    uncaught server exception (told apart from a page's own error messages by exception-like text)."""
    texts = page.locator("#zk_err:visible, .z-error:visible").all_inner_texts()
    boxes = page.locator(".z-messagebox-window:visible:has(.z-messagebox-error)").all_inner_texts()
    return texts + [t for t in boxes if EXCEPTION_RE.search(t)]


def zk_errors(page):
    """Number of ZK error boxes currently on the page."""
    return len(zk_error_texts(page))
