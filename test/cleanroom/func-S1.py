"""S1 Purchase Order functional items F1-F14, driven only by visible text.

    uv run --with playwright==1.59.0 python test/cleanroom/func-S1.py <page-url> <out-dir>

Writes <out-dir>/functional.json (one verdict per item: pass, fail or
untestable, with a note), <out-dir>/delivery-errors.json (console errors and ZK
error boxes seen while driving the page) and numbered screenshots for the
judges.
"""
import datetime
import json
import os
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from ab_judge_lib import (VIEWPORT, Grid, Untestable, button, button_enabled, can_open_dropdown, dismiss,  # noqa: E402
                          editable, feedback_after, field, number, page_text, pick, read, set_value, settle, type_into,
                          value_after, zk_errors)
from ab_judge_lib import wait_still  # noqa: E402

URL, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
results, console_errors, shot_no = {}, [], [0]


# The brief's two statuses. A page may show the status as a badge with no "Document Status" label.
STATUS_WORDS = ("Drafted", "Completed")


def doc_status(page):
    """The document status: the value after its label, or else the one visible element whose
    whole text is a status word. Anything else is untestable, never a guess."""
    try:
        return read(value_after(page, "Document Status"))
    except Untestable:
        pass
    found = page.evaluate("""words => Array.from(document.querySelectorAll('body *'))
        .filter(e => !e.children.length && e.offsetParent && words.includes((e.innerText || '').trim()))
        .map(e => e.innerText.trim())""", list(STATUS_WORDS))
    if len(found) != 1:
        raise Untestable(f"no 'Document Status' label, and {len(found)} visible status words: {found}")
    return found[0]


def shot(page, name):
    shot_no[0] += 1
    wait_still(page)
    page.screenshot(path=os.path.join(OUT, f"{shot_no[0]:02d}-{name}.png"))


def item(key):
    def wrap(fn):
        def run(page):
            try:
                ok, note = fn(page)
                results[key] = {"verdict": "pass" if ok else "fail", "note": note}
            except Untestable as e:
                results[key] = {"verdict": "untestable", "note": str(e)}
            except Exception as e:  # a crash in the page counts against the item, not the script
                results[key] = {"verdict": "untestable", "note": f"{type(e).__name__}: {e}"[:300]}
        return run
    return wrap


def totals(page):
    return {k: number(read(value_after(page, k)))
            for k in ("Total Lines", "Grand Total")} | {"Tax": number(read(value_after(page, tax_label(page))))}


def tax_label(page):
    for cand in ("Tax (5%)", "Tax 5%", "Tax (5 %)", "Tax"):
        try:
            value_after(page, cand)
            return cand
        except Untestable:
            continue
    raise Untestable("no Tax label")


def totals_match(page, grid):
    amounts = [number(grid.cell_text(r, "Line Amount")) for r in grid.rows()]
    t = totals(page)
    want = round(sum(amounts), 2)
    ok = (abs(t["Total Lines"] - want) < 0.011 and abs(t["Tax"] - round(want * 0.05, 2)) < 0.011
          and abs(t["Grand Total"] - (t["Total Lines"] + t["Tax"])) < 0.011)
    return ok, f"lines={amounts} totals={t}"


@item("F1")
def f1(page):
    v = value_after(page, "Document No.")
    return bool(read(v)) and not editable(v), f"value={read(v)!r} editable={editable(v)}"


@item("F14")
def f14(page):
    status = doc_status(page)
    return "draft" in status.lower(), f"status={status!r}"


@item("F2")
def f2(page):
    v = read(field(page, "Date Ordered"))
    t = datetime.date.today()
    hits = [t.strftime(f) for f in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y", "%b %d, %Y", "%d %b %Y",
                                    "%b %-d, %Y", "%Y-%m-%d")]
    return any(h in v for h in hits), f"value={v!r}"


@item("F9a")
def f9a(page):
    before = page_text(page)
    button(page, r"\bcomplete\b").click()
    msg = feedback_after(page, before)
    status = doc_status(page)
    shot(page, "complete-empty")
    dismiss(page)
    return bool(msg) and "complet" not in status.lower(), f"msg={msg[:120]!r} status={status!r}"


@item("F3")
def f3(page):
    vendor, currency = field(page, "Vendor"), lambda: read(value_after(page, "Currency"))
    pick(page, vendor, 0)
    first = currency()
    seen = [first]
    for i in range(1, 5):
        pick(page, field(page, "Vendor"), i)
        seen.append(currency())
        if seen[-1] and seen[-1] != first:
            break
    cur = value_after(page, "Currency")
    ok = bool(first) and len(set(seen)) > 1 and not editable(cur)
    return ok, f"currencies seen={seen} editable={editable(cur)}"


@item("F9b")
def f9b(page):
    # Read the text before the pick, not after it: a page whose refusal message follows the state
    # already shows "add at least one order line" once the warehouse is picked, and the click that
    # follows adds no new text although the message is on screen.
    before = page_text(page)
    pick(page, field(page, "Warehouse"), 0)
    button(page, r"\bcomplete\b").click()
    msg = feedback_after(page, before)
    status = doc_status(page)
    dismiss(page)
    return bool(msg) and "complet" not in status.lower(), f"msg={msg[:120]!r} status={status!r}"


@item("F4")
def f4(page):
    add = button(page, r"add|new line|\+")
    for _ in range(3):
        add.click()
        settle(page)
    grid = Grid(page, "Line No.")
    nos = [grid.cell_text(r, "Line No.") for r in grid.rows()]
    return nos == ["10", "20", "30"], f"line nos={nos}"


@item("F5")
def f5(page):
    grid = Grid(page, "Line No.")
    rows = grid.rows()
    for i, r in enumerate(rows[:3]):
        pick(page, grid.cell_input(r, "Product"), i)
    r0 = Grid(page, "Line No.").rows()[0]
    uom, price = grid.cell_text(r0, "UOM"), grid.cell_text(r0, "Unit Price")
    uom_inputs = grid.cell(r0, "UOM").locator("input")
    uom_editable = uom_inputs.count() > 0 and editable(uom_inputs.first.element_handle())
    return bool(uom) and bool(price) and not uom_editable, f"uom={uom!r} price={price!r} uom_editable={uom_editable}"


@item("F6")
def f6(page):
    grid = Grid(page, "Line No.")
    for i, q in enumerate((3, 2, 1)):
        set_value(page, lambda: grid.cell_input(grid.rows()[i], "Quantity"), q)
    set_value(page, lambda: grid.cell_input(grid.rows()[0], "Unit Price"), "12.50")
    r0 = grid.rows()[0]
    amt = number(grid.cell_text(r0, "Line Amount"))
    ok_line = abs(amt - 37.5) < 0.011
    ok_tot, note = totals_match(page, grid)
    shot(page, "three-lines")
    return ok_line and ok_tot, f"line1 amount={amt} (want 37.5); {note}"


@item("F12")
def f12(page):
    grid = Grid(page, "Line No.")
    names = [grid.cell_text(r, "Product") for r in grid.rows()[:3]]
    return len(names) == 3 and all(names) and len(set(names)) == 3, f"products shown={names}"


@item("F13")
def f13(page):
    grid = Grid(page, "Line No.")
    r1 = grid.rows()[1]
    want_price = number(grid.cell_text(r1, "Unit Price"))
    qty = number(grid.cell_text(grid.rows()[0], "Quantity"))
    pick(page, grid.cell_input(grid.rows()[0], "Product"), 1)
    r0 = Grid(page, "Line No.").rows()[0]
    price, amt = number(grid.cell_text(r0, "Unit Price")), number(grid.cell_text(r0, "Line Amount"))
    ok_tot, note = totals_match(page, Grid(page, "Line No."))
    ok = abs(price - want_price) < 0.011 and abs(amt - round(qty * want_price, 2)) < 0.011 and ok_tot
    return ok, f"price={price} (want {want_price}) amount={amt} (want {round(qty * want_price, 2)}); {note}"


@item("F8")
def f8(page):
    grid = Grid(page, "Line No.")
    verdicts = []
    for bad in ("0", "-1"):
        qty = grid.cell_input(grid.rows()[1], "Quantity")
        before = page_text(page)
        type_into(page, qty, bad)
        msg = feedback_after(page, before)
        if bad == "0":
            shot(page, "quantity-zero")
        dismiss(page)
        verdicts.append((bad, bool(msg), msg[:80]))
        page.keyboard.press("Escape")
        set_value(page, lambda: grid.cell_input(grid.rows()[1], "Quantity"), "2")
    return all(v[1] for v in verdicts), f"{verdicts}"


@item("F7")
def f7(page):
    grid = Grid(page, "Line No.")
    n = len(grid.rows())
    last = grid.rows()[-1]
    rm = last.locator(".z-button, button, .z-toolbarbutton, a, [class*=icon]").locator("visible=true")
    if not rm.count():
        raise Untestable("no remove control in the line")
    rm.last.click()
    settle(page)
    dismiss_confirm(page)
    rows = Grid(page, "Line No.").rows()
    ok_tot, note = totals_match(page, Grid(page, "Line No."))
    return len(rows) == n - 1 and ok_tot, f"rows {n}->{len(rows)}; {note}"


def dismiss_confirm(page):
    re = __import__("re")
    yes = page.locator(".z-messagebox-window:visible .z-button").filter(has_text=re.compile("yes|ok|remove|delete", 2))
    if not yes.count():
        # a confirmation drawn in the page (in the row or a bar), not a Messagebox
        yes = page.locator(".z-button:visible, button:visible").filter(has_text=re.compile(r"^\s*(yes|ok|confirm)\b", 2))
    if yes.count():
        yes.first.click()
        settle(page)


@item("F10")
def f10(page):
    button(page, r"\bcomplete\b").click()
    settle(page, 800)
    dismiss_confirm(page)
    status = doc_status(page)
    shot(page, "completed")
    still = []
    for lab in ("Vendor", "Warehouse", "Date Ordered", "Description"):
        try:
            h = field(page, lab)
            if editable(h) or (lab in ("Vendor", "Warehouse") and can_open_dropdown(h)):
                still.append(lab)
        except Untestable:
            pass
    grid = Grid(page, "Line No.")
    for r in grid.rows():
        for col in ("Product", "Quantity", "Unit Price"):
            ins = grid.cell(r, col).locator("input")
            if ins.count() and editable(ins.first.element_handle()):
                still.append(f"line {col}")
    for pat, name in ((r"add|new line|\+", "Add Line"), (r"\bsave\b", "Save"), (r"\bcomplete\b", "Complete")):
        try:
            if button_enabled(button(page, pat)):
                still.append(name)
        except Untestable:
            pass
    rm = [b for r in grid.rows() for b in r.locator(".z-button:visible, button:visible").all() if button_enabled(b)]
    if rm:
        still.append("remove line")
    return "complet" in status.lower() and not still, f"status={status!r} still editable={sorted(set(still))}"


@item("F11")
def f11(page):
    """Fresh page: vendor and one line, but no warehouse."""
    page.goto(URL)
    settle(page, 1500)
    pick(page, field(page, "Vendor"), 0)
    button(page, r"add|new line|\+").click()
    settle(page)
    grid = Grid(page, "Line No.")
    pick(page, grid.cell_input(grid.rows()[0], "Product"), 0)
    set_value(page, lambda: grid.cell_input(grid.rows()[0], "Quantity"), 1)
    before = page_text(page)
    button(page, r"\bcomplete\b").click()
    msg = feedback_after(page, before)
    status = doc_status(page)
    shot(page, "complete-no-warehouse")
    dismiss(page)
    return bool(msg) and "complet" not in status.lower(), f"msg={msg[:120]!r} status={status!r}"


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT)
        page.on("console", lambda m: m.type == "error" and console_errors.append(m.text))
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        resp = page.goto(URL)
        settle(page, 1500)
        shot(page, "initial")
        zk_err = [zk_errors(page)]
        if resp.status >= 400 or zk_err[0]:
            for k in [f"F{i}" for i in range(1, 15)]:
                results[k] = {"verdict": "untestable", "note": f"page failed to load (HTTP {resp.status})"}
        else:
            for step in (f14, f1, f2, f9a, f3, f9b, f4, f5, f6, f12, f13, f8, f7, f10, f11):
                step(page)
                zk_err.append(zk_errors(page))
            a, b = results.pop("F9a"), results.pop("F9b")
            both = [a["verdict"], b["verdict"]]
            results["F9"] = {"verdict": "pass" if both == ["pass", "pass"] else
                             "untestable" if "untestable" in both and "fail" not in both else "fail",
                             "note": f"no vendor: {a['note']} || no lines: {b['note']}"}
        browser.close()
    order = sorted(results, key=lambda k: int(k[1:]))
    json.dump({k: results[k] for k in order}, open(os.path.join(OUT, "functional.json"), "w"), indent=2, ensure_ascii=False)
    json.dump({"console_errors": console_errors, "zk_error_boxes_max": max(zk_err)},
              open(os.path.join(OUT, "delivery-errors.json"), "w"), indent=2, ensure_ascii=False)
    for k in order:
        print(f"{k:4} {results[k]['verdict']:10} {results[k]['note'][:150]}")
    print("console errors:", len(console_errors), " zk error boxes:", max(zk_err))


main()
