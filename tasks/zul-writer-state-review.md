# zul-writer：自我檢查補上「頁面狀態」（NS9）

來源：`tasks/zul-writer-ab-comparison.md` §8.6 的 S4 pilot。A 組（skill 3.2.0）功能 12/12，但美觀與易用評分扣在各種頁面狀態沒有顧到。
使用者指示：先改 skill；能用腳本做到的優先，做不到才用文字描述。

第一階段的 A 組仍固定用 tag `v3.2.0`（`make-ab-sandbox.sh` 的 `SKILL_REF`），所以這裡的修改不影響第一階段；改完後依 D13 只重跑 A 組。

## 1. 要解決的問題（S4 pilot A 組，評審 D17 提示詞）

| # | 問題 | 嚴重度 | 能否用腳本量 |
|---|---|---|---|
| 1 | 付款清單固定高度，Cedar 的第 3 筆被切掉，沒有捲軸 | P1 | **能**：實測清單本體內容高 158px、可見 125px，3 列只有 2 列完整可見，捲軸寬 0 |
| 2 | 按鈕停用了，旁邊沒說原因 | P2 | **部分**：能列出「首次畫面就停用的按鈕」，原因有沒有寫出來要人判斷 |
| 3 | 清單空白時的文字像「沒有資料」，應該是「請先選客戶」 | P2 | **部分**：能列出每個空清單和它的空白提示文字，用詞要人判斷 |
| 4 | 列上錯誤訊息被「…」截斷 | P2 | **已能**：`clipped-text` 抓得到；問題是預覽沒畫到錯誤狀態 → 文字引導去畫 |
| 5 | 還沒選付款時 Remaining 顯示綠色 0.00，像「已平衡」 | P2 | 不能（語意） |
| 6 | 單選清單沒有單選鈕，看不出能點 | P2 | 不能可靠判斷（ZK 預設的選取高亮也是常見做法） |
| 7 | 換付款時悄悄清掉已輸入的金額 | P2 | 不能（行為） |
| 8 | 說明文字用錯誤紅色、成功訊息出現兩次 | P3 | 不能（語意） |

另一個根因：A 組自我檢查時預選的是第一個客戶（2 筆付款），沒畫到資料最多的 Cedar（3 筆），所以第 1 項在預覽裡根本看不到。

## 2. 腳本（`scripts/preview/`）

- [x] **S1 新版面規則 `rows-out-of-view`**（`js/layout-audit.js`）：grid／listbox／tree 的本體固定高度、把列切掉時回報
      `listbox#paymentList | 2 of 3 rows in view; no scrollbar drawn`。
      只在「看起來像放得下、其實被切掉」時才回報，長清單正常捲動不算：條件為沒有畫出捲軸，或被切掉的列數少（門檻用現有測試頁校正）。
      → 驗證：pilot-S4-A 的頁面選 Cedar 時回報；`test/valid/` 既有頁面不新增誤報；`run-preview-tests.py` 加一組正、反例。
- [x] **S2 新區塊 `DISABLED:`**：列出首次畫面就停用的按鈕／toolbarbutton／menuitem 和它的文字。和 `STATE:` 一樣只列事實，不判對錯。
      → 驗證：pilot-S4-A 首次畫面列出 `Allocate`；沒有停用按鈕時整個區塊省略。
- [x] **S3 新區塊 `EMPTY:`**：列出沒有任何列的 grid／listbox／tree，以及它的空白提示文字（或「沒有空白提示」）。
      → 驗證：pilot-S4-A 首次畫面列出兩個清單和 `No payments to allocate`、`No open invoices`。
- [x] `--report json` 同步帶出三項；`emit.py` 的區塊順序與省略規則和 `STATE:`、`HIDDEN:` 一致。

## 3. 文字（`SKILL.md` Step 5、`references/preview-guidelines.md`）

- [x] **T1 要畫哪些狀態**：除了首次畫面，再用 `@Init` 預選（畫完還原，既有做法）畫出：
      資料最多的那筆（清單最長）、一個錯誤狀態（輸入一個會被拒絕的值）。
- [x] **T2 讀 `DISABLED:`／`EMPTY:` 的規則**：停用的主要動作要在旁邊說明原因；空白提示要說「下一步做什麼」，不要說成「沒有資料」。
- [x] **T3 狀態用詞檢查清單**（腳本量不到的 5–8 項，每項一句）：「還沒有值」不能看起來像成功；單選清單要有選取提示；
      換上層選擇會丟掉輸入時要先提醒；一般說明不用錯誤色；同一個結果只顯示一次訊息。
- [x] `What to fix` 清單加上 `rows-out-of-view`、`DISABLED:`、`EMPTY:` 的處理方式。

## 4. 版本與驗證

- [x] 版本 3.2.0 → 3.3.0（新功能）：`SKILL.md` 的 `metadata.version` 與 `marketplace.json` 一起改；`python3 test/run-version-consistency.py` 通過。
- [x] `test/run-preview-tests.py`、`test/run-regression.py` 全部通過，0 skipped。
- [x] 用 pilot-S4-A 的交付物實際跑一次新預覽，貼出三項輸出。
- [ ] 打 tag `v3.3.0`（不推送），之後依 D13 用 `SKILL_REF=v3.3.0` 只重跑 A 組 6 次。

## 5. 不做的事

- 不判斷用詞好壞、不自動修改頁面：三項腳本只列事實，判斷留給寫頁面的 agent。
- 不做「單選清單沒有單選鈕」的驗證器警告：ZK 預設的選取高亮是常見做法，警告會變成雜訊（改列在 T3 文字）。

## 6. 結果（2026-12-16）

- 腳本由 subagent 實作，證據在 `tasks/evidence-state-review.md`；我另外自己跑了一次：`run-preview-tests.py` 47 checks、0 failed（含新增的 A31、A32）；
  `run-regression.py` 0 regression、3 still quarantined（與之前相同）；`run-version-consistency.py` 通過。
- `rows-out-of-view` 觸發條件：清單本體內容超出可見高度、沒有畫出捲軸、且只被切掉 1–2 列。用全部 showcase 頁面、fixtures 和 `test/valid` 校正，只有刻意做的反例觸發，沒有誤報。
  門檻 2 是從唯一的實測案例推出的，既有頁面沒有落在門檻附近的例子，所以無法區分 2 與 3。有畫捲軸（傳統主題）的清單一律不報。
- pilot-S4-A 實測：預選 Cedar 時回報 `rows-out-of-view | listbox#paymentList | 2 of 3 rows in view; no scrollbar drawn`；
  首次畫面 `DISABLED:` 列出 Allocate，`EMPTY:` 列出兩個清單和它們的空白提示。
- 文字：Step 5 新增三節（讀 `DISABLED:`／`EMPTY:`、要多畫的兩個狀態、量不到的五條規則）與一條 What to fix；
  `preview-guidelines.md` 原本教「用 `items.get(0)` 預選」，正是 A 組沒看到問題的原因，改成預選資料最多的那筆。
- 看到但沒處理：長清單正常捲動時，既有的 `clipped-text` 會對每個被切掉的儲存格各報一行，且方框尺寸印成負數（例如 `box is -36px`）。這是原本就有的行為，另案處理。
