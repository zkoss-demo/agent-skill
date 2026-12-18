"""S4 Payment allocation functional items F1-F12, driven only by visible text.

    uv run --with playwright==1.59.0 python test/cleanroom/func-S4.py <page-url> <out-dir>

The sample data is the writer's own, so the script reads it off the page first
and derives every expected number from what it read: it picks a customer with
a payment smaller than that customer's open invoices, so that ticking invoices
can use the payment up and push Remaining below zero.

Writes the same files as func-S1.py: functional.json, delivery-errors.json and
numbered screenshots.
"""
import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from ab_judge_lib import (VIEWPORT, Grid, Untestable, button, button_enabled, dismiss, editable, feedback_after, field,  # noqa: E402
                          number, page_text, read, set_value, settle, type_into, value_after,
                          zk_error_texts, zk_errors)
from ab_judge_lib import wait_still  # noqa: E402
from ab_judge_lib import pick as _pick  # noqa: E402

URL, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
results, console_errors, server_errors, shot_no, PAGE = {}, [], [], [0], [None]
EPS = 0.011
PAY_COLS = ("Document No.", "Date", "Amount", "Available")
INV_COLS = ("Document No.", "Date", "Due Date", "Days Overdue", "Grand Total", "Open Amount")


def shot(page, name):
    shot_no[0] += 1
    wait_still(page)
    page.screenshot(path=os.path.join(OUT, f"{shot_no[0]:02d}-{name}.png"))


def note_errors():
    """Record server-error boxes now on the page; they are closed by close_boxes."""
    for t in zk_error_texts(PAGE[0]):
        if t not in server_errors:
            server_errors.append(t)


def verdict(key, fn, *args):
    before = len(server_errors)
    try:
        ok, note = fn(*args)
        results[key] = {"verdict": "pass" if ok else "fail", "note": note}
    except Untestable as e:
        results[key] = {"verdict": "untestable", "note": str(e)}
    except Exception as e:  # a crash in the page counts against the item, not the script
        results[key] = {"verdict": "untestable", "note": f"{type(e).__name__}: {e}"[:300]}
    note_errors()
    if len(server_errors) > before:  # the user saw a server error during this item
        results[key] = {"verdict": "fail",
                        "note": f"server error: {' '.join(server_errors[before].split())[:120]} | {results[key]['note']}"[:300]}


def pick(page, btn, index):
    _pick(page, btn, index)
    close_boxes(page)


# --- reading the page -------------------------------------------------------

def pays(page):
    return Grid(page, "Available")


def invs(page):
    return Grid(page, "Open Amount")


def amount(text):
    return 0.0 if not (text or "").strip() else number(text)


def pay_rows(page):
    g = pays(page)
    return [{"doc": g.cell_text(r, "Document No."), "avail": amount(g.cell_text(r, "Available"))} for r in g.rows()]


def ticked(row):
    return row.evaluate("""e => { const c = e.querySelector('input[type=checkbox]');
        return c ? c.checked : /-selected/.test(e.className); }""")


def inv_rows(page):
    g = invs(page)
    out = []
    for r in g.rows():
        t = ticked(r)
        out.append({"doc": g.cell_text(r, "Document No."), "open": amount(g.cell_text(r, "Open Amount")),
                    "ticked": t,
                    "applied": amount(g.cell_text(r, "Applied")) if t else 0.0,
                    "discount": amount(g.cell_text(r, "Discount")) if t else 0.0,
                    "writeoff": amount(g.cell_text(r, "Write-off")) if t else 0.0})
    return out


def inv_row(page, doc):
    g = invs(page)
    for r in g.rows():
        if g.cell_text(r, "Document No.") == doc:
            return g, r
    raise Untestable(f"invoice {doc} not in the list")


def remaining(page):
    """The number shown for Remaining, or None when nothing is shown."""
    try:
        return number(read(value_after(page, "Remaining")))
    except Untestable:
        pass
    m = re.search(r"Remaining[^\d\n-]{0,20}\n?\s*[^\d\n-]{0,6}(-?[\d,]+(?:\.\d+)?)", page_text(page), re.I)
    return float(m.group(1).replace(",", "")) if m else None


def applied_sum(page):
    return round(sum(i["applied"] for i in inv_rows(page) if i["ticked"]), 2)


def tick(page, doc):
    _, r = inv_row(page, doc)
    # ZK 11 draws the box over a hidden input, so click what is drawn when there is one.
    for sel in (".z-checkbox-mold", ".z-listitem-checkable", "input[type=checkbox]"):
        box = r.locator(sel).locator("visible=true")
        if box.count():
            box.first.click()
            settle(page)
            close_boxes(page)  # a warning here is not graded, and a modal one would block the next click
            return
    raise Untestable("invoice rows have no tick box")


def select_payment(page, doc):
    g = pays(page)
    for r in g.rows():
        if g.cell_text(r, "Document No.") == doc:
            radio = r.locator("input[type=radio]")
            (radio.first if radio.count() else g.cell(r, "Document No.")).click()
            settle(page)
            close_boxes(page)
            return
    raise Untestable(f"payment {doc} not in the list")


def set_cell(page, doc, col, value):
    set_value(page, lambda: invs(page).cell_input(inv_row(page, doc)[1], col), value)


def confirm_yes(page):
    yes = page.locator(".z-messagebox-window:visible .z-button").filter(has_text=re.compile("yes|ok|allocate", re.I))
    if yes.count():
        yes.first.click()
        settle(page)


def close_boxes(page):
    note_errors()
    for _ in range(3):
        dismiss(page)
    page.keyboard.press("Escape")
    settle(page, 200)


# --- the items --------------------------------------------------------------

def scan_customers(page):
    """F1: every customer shows its own payments and invoices, with all columns."""
    field_ = lambda: field(page, "Customer")  # noqa: E731
    seen, problems = [], []
    for i in range(8):
        try:
            pick(page, field_(), i)
        except Untestable as e:
            if "items" in str(e) and i >= 2:
                break
            raise
        p, v = pay_rows(page), inv_rows(page)
        seen.append({"index": i, "payments": p, "invoices": v})
        if i == 0:
            shot(page, "customer-picked")
            for name, g, cols in (("payments", pays(page), PAY_COLS), ("invoices", invs(page), INV_COLS)):
                for c in cols:
                    try:
                        g.col(c)
                    except Untestable:
                        problems.append(f"{name} lacks {c}")
    docs = [{d["doc"] for d in s["payments"] + s["invoices"]} for s in seen]
    empty = [s["index"] for s in seen if not s["payments"] or not s["invoices"]]
    shared = [(a, b) for a in range(len(docs)) for b in range(a + 1, len(docs)) if docs[a] & docs[b]]
    ok = len(seen) >= 2 and not empty and not shared and not problems
    return ok, f"customers={len(seen)} empty={empty} sharing docs={shared} missing columns={problems}", seen


def choose(seen):
    """A customer and payment such that the payment is smaller than the customer's open invoices;
    preferably larger than the first invoice, so ticking in order gives a full and then a partial Applied."""
    best = None
    for s in seen:
        total = sum(i["open"] for i in s["invoices"])
        for p in s["payments"]:
            if 0 < p["avail"] < total - EPS and len(s["invoices"]) >= 2:
                key = (p["avail"] > s["invoices"][0]["open"] + EPS, len(s["payments"]) >= 2, -p["avail"])
                if best is None or key > best[0]:
                    best = (key, s, p)
    if not best:
        raise Untestable("no customer has a payment smaller than its open invoices")
    return best[1], best[2]


def run(page):
    scan = {}

    def f1():
        ok, note, scan["seen"] = scan_customers(page)
        return ok, note

    verdict("F1", f1)
    if "seen" not in scan:
        raise Untestable("customer scan failed")
    cust, pay = choose(scan["seen"])
    pick(page, field(page, "Customer"), cust["index"])
    select_payment(page, pay["doc"])
    avail = pay["avail"]
    state = {}

    def f2_f5():
        steps, rems = [], []
        rem0 = remaining(page)
        rems.append((rem0, avail))
        for inv in cust["invoices"]:
            rem_before = round(avail - applied_sum(page), 2)
            if rem_before <= EPS:
                break
            tick(page, inv["doc"])
            row = next(i for i in inv_rows(page) if i["doc"] == inv["doc"])
            want = round(min(inv["open"], rem_before), 2)
            steps.append((inv["doc"], row["applied"], want, row["ticked"]))
            rems.append((remaining(page), round(avail - applied_sum(page), 2)))
        shot(page, "ticked")
        state["steps"] = steps
        ok2 = len(steps) >= 2 and all(t and abs(a - w) < EPS for _, a, w, t in steps)
        ok5 = all(r is not None and abs(r - w) < EPS for r, w in rems)
        results["F5"] = {"verdict": "pass" if ok5 else "fail", "note": f"(shown, expected) remaining={rems}"}
        return ok2, f"(invoice, applied, expected, ticked)={steps}"

    verdict("F2", f2_f5)
    if "steps" not in state:
        results.setdefault("F5", {"verdict": "untestable", "note": "ticking failed"})
        raise Untestable("could not tick invoices")
    first = state["steps"][0][0]

    def f3():
        g, r = inv_row(page, first)
        vals = {c: g.cell_text(r, c) for c in ("Discount", "Write-off")}
        eds = {c: editable(g.cell_input(r, c)) for c in ("Discount", "Write-off")}
        ok = all(amount(v) == 0 for v in vals.values()) and all(eds.values())
        return ok, f"values={vals} editable={eds}"

    def f4():
        inv = next(i for i in inv_rows(page) if i["doc"] == first)
        over = round(inv["open"] - inv["applied"] - inv["discount"] + 1, 2)
        g, r = inv_row(page, first)
        before = page_text(page)
        type_into(page, g.cell_input(r, "Write-off"), over)
        msg = feedback_after(page, before)
        shot(page, "over-open-amount")
        close_boxes(page)
        after = next(i for i in inv_rows(page) if i["doc"] == first)
        kept = after["applied"] + after["discount"] + after["writeoff"] > inv["open"] + EPS
        allocate_off = not button_enabled(button(page, r"^\s*allocate\s*$"))
        if amount(invs(page).cell_text(inv_row(page, first)[1], "Write-off")) != 0:
            set_cell(page, first, "Write-off", 0)
            close_boxes(page)
        return bool(msg) and (not kept or allocate_off), (f"entered write-off {over}; msg={msg[:100]!r}; "
                                                          f"value kept on page={kept}; allocate disabled={allocate_off}")

    def f10():
        last_doc = state["steps"][-1][0]
        row = next(i for i in inv_rows(page) if i["doc"] == last_doc)
        before = remaining(page)
        tick(page, last_doc)
        after = remaining(page)
        still = next(i for i in inv_rows(page) if i["doc"] == last_doc)["ticked"]
        want = round(before + row["applied"], 2)
        tick(page, last_doc)  # tick it again for the next items
        close_boxes(page)
        ok = not still and after is not None and abs(after - want) < EPS
        return ok, f"untick {last_doc} (applied {row['applied']}): remaining {before} -> {after}, want {want}"

    def f6():
        rows = inv_rows(page)
        partial = [i for i in rows if i["ticked"] and i["applied"] + i["discount"] + i["writeoff"] < i["open"] - EPS]
        if partial:
            doc, restore = partial[0]["doc"], partial[0]["applied"]
            target = round(partial[0]["open"] - partial[0]["discount"] - partial[0]["writeoff"], 2)
        else:
            free = [i for i in rows if not i["ticked"]]
            if not free:
                raise Untestable("no invoice left to push Remaining below zero")
            doc, restore, target = free[0]["doc"], None, free[0]["open"]
            tick(page, doc)
            close_boxes(page)
        before = page_text(page)
        g, r = inv_row(page, doc)
        type_into(page, g.cell_input(r, "Applied"), target)
        msg = feedback_after(page, before)
        rem = remaining(page)
        shot(page, "remaining-negative")
        close_boxes(page)
        opens = {i["doc"]: i["open"] for i in inv_rows(page)}
        before2 = page_text(page)
        alloc = button(page, r"^\s*allocate\s*$")
        msg2, enabled = "", button_enabled(alloc)
        if enabled:
            alloc.click()
            settle(page, 600)
            msg2 = feedback_after(page, before2)
            if "?" in msg2:
                confirm_yes(page)
                msg2 = feedback_after(page, before2)
        close_boxes(page)
        opens_after = {i["doc"]: i["open"] for i in inv_rows(page)}
        blocked = opens_after == opens
        if restore is None:
            tick(page, doc)
        else:
            set_cell(page, doc, "Applied", restore)
        close_boxes(page)
        told = bool(msg) or bool(msg2) or (rem is not None and rem < 0)
        return told and blocked, (f"set Applied of {doc} to {target}: remaining={rem} msg={msg[:80]!r}; "
                                  f"allocate enabled={enabled} msg={msg2[:80]!r} "
                                  f"lists unchanged={blocked}")

    def f9():
        others = [p for p in cust["payments"] if p["doc"] != pay["doc"]]
        if not others:
            raise Untestable("customer has one payment")
        other = others[0]
        select_payment(page, other["doc"])
        rem = remaining(page)
        want = round(other["avail"] - applied_sum(page), 2)
        shot(page, "other-payment")
        select_payment(page, pay["doc"])
        close_boxes(page)
        return rem is not None and abs(rem - want) < EPS, f"payment {other['doc']}: remaining={rem}, want {want}"

    verdict("F3", f3)
    verdict("F4", f4)
    verdict("F10", f10)
    verdict("F6", f6)
    verdict("F9", f9)

    # Allocation: use the payment up, then check the lists.
    def top_up():
        for inv in cust["invoices"]:
            if round(avail - applied_sum(page), 2) <= EPS:
                break
            row = next((i for i in inv_rows(page) if i["doc"] == inv["doc"]), None)
            if row and not row["ticked"]:
                tick(page, inv["doc"])
                close_boxes(page)

    top_up()
    snap_inv = inv_rows(page)
    picked = [i for i in snap_inv if i["ticked"]]
    used = round(sum(i["applied"] for i in picked), 2)
    snap_pay = {p["doc"]: p["avail"] for p in pay_rows(page)}
    before = page_text(page)
    button(page, r"^\s*allocate\s*$").click()
    settle(page, 600)
    msg = feedback_after(page, before)
    if "?" in msg:
        confirm_yes(page)
        msg = feedback_after(page, before)
    shot(page, "allocated")
    close_boxes(page)
    after_inv = {i["doc"]: i["open"] for i in inv_rows(page)}
    after_pay = {p["doc"]: p["avail"] for p in pay_rows(page)}

    def f7():
        wrong = []
        for i in snap_inv:
            want = round(i["open"] - (i["applied"] + i["discount"] + i["writeoff"] if i["ticked"] else 0), 2)
            got = after_inv.get(i["doc"])
            if want <= EPS:
                if got is not None:
                    wrong.append(f"{i['doc']} should be gone, shows {got}")
            elif got is None or abs(got - want) > EPS:
                wrong.append(f"{i['doc']} open {got}, want {want}")
        want_pay = round(snap_pay.get(pay["doc"], avail) - used, 2)
        got_pay = after_pay.get(pay["doc"])
        if want_pay > EPS and (got_pay is None or abs(got_pay - want_pay) > EPS):
            wrong.append(f"payment available {got_pay}, want {want_pay}")
        return not wrong and bool(picked), f"allocated {len(picked)} invoices, {used}; problems={wrong}"

    def f8():
        n = len(picked)
        words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
        ok = bool(re.search(rf"\b({n}|{words.get(n, '#')})\b", msg, re.I))
        return ok, f"msg={msg[:120]!r}, want the number {n}"

    def f11():
        if round(snap_pay.get(pay["doc"], avail) - used, 2) > EPS:
            raise Untestable(f"payment was not used up (used {used} of {avail})")
        return pay["doc"] not in after_pay, f"payments after: {sorted(after_pay)}"

    def f12():
        other = next(s for s in scan["seen"] if s["index"] != cust["index"])
        pick(page, field(page, "Customer"), other["index"])
        docs = {i["doc"] for i in inv_rows(page)} | {p["doc"] for p in pay_rows(page)}
        want = {d["doc"] for d in other["payments"] + other["invoices"]}
        left = [i["doc"] for i in inv_rows(page) if i["ticked"]]
        rem = remaining(page)
        fresh = rem is None or abs(rem) < EPS or any(abs(rem - p["avail"]) < EPS for p in other["payments"])
        shot(page, "other-customer")
        return docs == want and not left and fresh, (f"lists match new customer={docs == want} "
                                                     f"ticked left={left} remaining={rem}")

    verdict("F7", f7)
    verdict("F8", f8)
    verdict("F11", f11)
    verdict("F12", f12)


def main():
    keys = [f"F{i}" for i in range(1, 13)]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT)
        page.set_default_timeout(8000)
        PAGE[0] = page
        page.on("console", lambda m: m.type == "error" and console_errors.append(m.text))
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        resp = page.goto(URL)
        settle(page, 1500)
        shot(page, "initial")
        zk_err = zk_errors(page)
        if resp.status >= 400 or zk_err:
            note = f"page failed to load (HTTP {resp.status})"
        else:
            try:
                run(page)
                note = "not reached"
            except Untestable as e:
                note = str(e)
            except Exception as e:
                note = f"{type(e).__name__}: {e}"[:300]
            note_errors()
            zk_err = max(zk_err, zk_errors(page), len(server_errors))
        for k in keys:  # an item a server error kept us from reaching fails
            results.setdefault(k, {"verdict": "fail", "note": f"not reached after server error | {note}"[:300]}
                               if server_errors else {"verdict": "untestable", "note": note})
        browser.close()
    json.dump({k: results[k] for k in keys}, open(os.path.join(OUT, "functional.json"), "w"), indent=2,
              ensure_ascii=False)
    json.dump({"console_errors": console_errors, "zk_error_boxes_max": zk_err, "server_errors": server_errors},
              open(os.path.join(OUT, "delivery-errors.json"), "w"), indent=2, ensure_ascii=False)
    for k in keys:
        print(f"{k:4} {results[k]['verdict']:10} {results[k]['note'][:160]}")
    print("console errors:", len(console_errors), " zk error boxes:", zk_err)


main()
