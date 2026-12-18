# preview：以 label 定位 --type/--select，以及 below-fold「被折線切一半」

## 做了什麼

1. `--select` / `--type` 的 locator 落在非 form control（label、標題、cell）時，改作用在該文字所指的 control。
   - 解析規則（與 `locate.py` 模組說明、`preview-guidelines.md` 一致）：
     1. label 的 HTML `for` 指向的元素；
     2. 否則為 label 之後、在其 parent 內的第一個 form control，找不到就往 grandparent 擴大（同一 row 的下一個，否則同一容器中其下的第一個）。
   - Form control：textbox、intbox、decimalbox、doublebox、longbox、datebox、timebox、spinner、doublespinner、combobox、bandbox、chosenbox、selectbox、`listbox mold="select"`、純 HTML input/select/textarea（不含 checkbox/radio/button）。`--type` 作用在內部 text input，`--select` 作用在 dropdown 本身。
   - 已經是 control 的 locator（`$statusBox`、`$cb input`）不變。label 指到錯誤種類的 control（`--type` 對 readonly combobox）會失敗，不會跳到下一個欄位。
   - `text=` 的 `=` 屬於 locator 前綴：`text=Status=Resolved` → locator `text=Status`、項目 `Resolved`（`steps.py` 的 `_split` 從前綴後開始找分隔符）。label 本身含 `=` 的寫不出 `text=` 形式，文件已註明改用 `$id`/CSS。
2. `--select`/`--type` 無匹配時，`try:` 列出該 step 可操作的 control（select：dropdown；type：可編輯 text input），優先 label 形式（`text=Status`），否則 `$id`，依與 miss 用字的相似度排序、上限 5；沒有任何 control 時退回舊的 widget 建議。`--click` 不變。
3. `below-fold`：主要動作按鈕「一部分在 viewport、底部被切掉」是 defect（同一 rule，`measured.informational=false`，沿用 feedback-far 的機制）。整個在折線下方仍是 informational。`common.is_informational()` 改為：finding 自己有 `informational` 就以它為準，否則看 rule 集合。

## 修改檔案

- `skills/zul-writer/scripts/preview/js/locate.js`、`locate.py`、`steps.py`、`capture.py`、`cli.py`（help）
- `skills/zul-writer/scripts/preview/js/layout-audit.js`、`common.py`
- `skills/zul-writer/references/preview-guidelines.md`（locator 表、「Reaching a state」、label 段落、miss 段落、below-fold 列、`--fail-on-layout`）、`skills/zul-writer/SKILL.md`（各一句）
- `test/run-preview-tests.py`（A61–A63）；fixtures：`test/preview-fixtures/label-controls.zul`、`layout-main-action-cut-by-fold.zul`、`layout-main-action-cut-secondary.zul`

## I11 sandbox（ticket.zul，1366x768，launcher 2.1.0）前後

| 情境 | 之前 | 之後 |
|---|---|---|
| `--select 'text=Status=Resolved'` | `no match \| select text = Status=Resolved \| nothing on the page matches it`（被拆成 selector `text`） | `ok (server) \| select text=Status = Resolved` |
| `--select '$statusBox=Resolved'`（miss） | `... -- try: @label[value="Status"]` | `... -- try: text=Status, text=Assignee, text=Priority` |
| `--type 'text=Subject=x'`（miss） | `nothing on the page matches it` | `... -- try: text=Reply to Dana`（頁面上唯一可編輯的欄位） |
| 初始渲染 layout | `SUMMARY: nothing to fix measured` | `below-fold \| button "Send reply" \| main action cut by the fold: 20 of 36 px visible`（SUMMARY: LAYOUT 1） |

「Send reply」可見 20/36 px（55%）；舊規則以「至少一半可見」視為在第一屏，所以不報。新規則不論可見多少，被切就是 defect。

## 誤報檢查（measured）

- showcase 全部 53 個 `.zul`（含 preview-fixtures）以 `--run-controllers` 渲染，三種 viewport：1366x768、1280x720、1440x900。三次輸出中 `cut by the fold` 為 0 筆（rendered 頁面 52／52／49 個 `STATUS: ok`，其餘為刻意出錯的 fixture）。
- `below-fold` 的其他行（標題區段）與改動無關，沒有新增。
- `uv run --with lxml python test/run-regression.py`：0 regressions, 0 stale, 0 orphans, 3 still quarantined。

## 測試

- `test/run-preview-tests.py`：87 checks（原 84，新增 A61–A63）。84 通過，失敗 3 個皆為已知的 A23、A28、A29d。
- A61：`text=`/`=` 拆分（含 `text=Notes=a=b`、`text=Notes=`、`input[name=q]=a=b`）；label 選 combobox（無 id）、label 在 grid row 內輸入、`$reporterLabel` 指到 label；對 readonly combobox 的 `--type` 失敗。
- A62：`--select`/`--type` miss 的候選（select 只列 combobox，type 只列 textbox）與 CLICKS 行結尾；`--click` 候選不含 `text=`。
- A63：被切的按鈕輸出該行且 `is_informational` 為 false；主要動作整個在畫面內（含另一個被切的次要填色按鈕）不報。完全在折線下的情況由既有 A54 負責。
- `cc_review.py --diff HEAD`：ACT 0、WARN 9（見回報）。

## 保留的限制

- 對「失敗」（找到了但不是可用的種類）的 step，`try:` 仍是舊的 widget 候選（例如 `--type text=Status=x` 指到 readonly combobox 仍提示 `@label[value="Status"]`）。需求只涵蓋「無匹配」，未動。
- label 指派採「之後第一個 control」，同列沒有 control 時會取下一列的第一個；已寫入文件。

## Commit

branch improvement-loop，主旨 `feat(zul-writer): --type/--select by label, and a main action cut by the fold is a defect`（hash 見 `git log`；未 push，未 bump 版本）
