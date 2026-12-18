# feedback-far 規則：證據

分支 improvement-loop，未 push，未 bump 版本。

## 規則做了什麼

- 最後一個 step 之前，用同一支 `layout-audit.js`（phase `before`）存下頁面可見文字；step 穩定後再跑一次（phase `after`）做 diff。before 那次的 rule findings 丟掉，整個 audit 約 23 ms（measured，T10 `--debug`）。
- 「訊息」= 新出現或文字改變的節點，且把所有數字遮成 `#` 後，頁面上該文字的數量比之前多。重算的 total（`Total 344.05` -> `Total 350.00`）遮罩後相同，不算訊息；原本 hidden / 空的 label 變成有字，算。
- 排除：step 自己 type / select 的文字（完全相等）、table/list/tree row、按鈕 / tab / menu / 控制項內的文字、window title / caption、popup（`.z-notification`、`.z-errorbox` 等，由 popup-covers 負責）、step 開出的 window，以及一次新增超過 3 段文字（視為新畫面：tab、dialog、drill-down）。
- 兩種輸出：
  - (a) 完全看不到（超出 viewport 或被 container 捲走）：**defect**，`--fail-on-layout` exit 4。
  - (b) 在 viewport 內，但和 step target 在較大軸上的間距 > **200 px**：**informational**，exit 0。
- 一條規則、兩種處置：finding 的 `measured.informational` 決定；`common.is_informational()` 取代 cli.py 原本只看 rule 名稱的判斷（既有三條規則行為不變）。
- target 在 step 後消失（關掉的 dialog 的 Save）時沒有可量的位置，只做 (a)。

## 門檻 200 px 怎麼量的

用門檻 0 掃描，記錄所有新訊息與 target 的間距（measured）：

| 情境 | 間距 | 性質 |
|---|---|---|
| I09 缺欄位錯誤，在 Submit 旁 | 14 px | 合理 |
| bank-reconciliation 切 Reconciled tab，面板第一行 | 27 px | 合理 |
| bank-reconciliation 切 All tab，左對齊的面板文字 | 109 px（另 27 px 垂直） | 合理 |
| T10 tree 輸入 Quantity=0 的錯誤（頁面頂端） | 307 px 左、124 px 上 | judge 認為太遠 |
| T10 Add 表單 Qty=0 的錯誤（在 Name 欄下） | 304 px 左、8 px 下 | judge 認為太遠 |

合理的最大 109、太遠的最小 304；200 在兩側都留有空間。取樣少，是 measured 的下界與上界，不是統計。

## 三個 sandbox 的規則輸出（門檻 200，viewport 1366x768）

| 頁面 / steps | 之前（HEAD） | 之後 |
|---|---|---|
| T10 `--type '$bomTree .z-treerow:nth-child(3) .z-decimalbox=0'` | 無 LAYOUT | `feedback-far \| label "Quantity of "Frame Tube Set" must be gr…" \| appeared 307 px left of and 124 px above decimalbox in column "Quantity" of row "Frame Tube Set" (step 1: --type)` |
| T10 click Hub, type name/qty=0, click Add | 無 LAYOUT | `feedback-far \| label "Qty must be greater than 0." \| appeared 304 px left of and 8 px below button#addBtn "Add component" (step 4: --click)` |
| T10 qty=3（total 重算）、Add 成功 | 無 LAYOUT | 無（stdout 與 HEAD 完全相同，diff 驗證 total 不算訊息） |
| I09 click Submit | `LAYOUT: below-fold 1` | 另加 `feedback-far \| label "Submitted" \| not visible: 234 px above the viewport, after acting on button[label="Submit for approval"] (step 1: --click)` |
| I09 清空 Justification 再 Submit | below-fold 1 | 不變（訊息在 Submit 旁 14 px） |
| T09 選時段、選時長、輸入姓名、Save | 無 | 無（Save 的 dialog 已關，target 消失；確認訊息離 Save 原位置 70 px） |
| T09 click Tom Becker（開 details dialog） | 無 | 無（新 window 的文字不算） |

## 沒抓到的（要如實說）

1. **I09「缺欄位訊息只出現在 Submit 旁，不在空欄位」**：規則量的是與 step target 的距離，不是訊息所屬的欄位。訊息在 Submit 旁 14 px，所以不會 fire。這需要知道「訊息講的是哪個欄位」，超出本規則。
2. **T09「確認訊息離新 booking 方塊很遠」**：step 的 target 是 dialog 的 Save，送出後 dialog 關閉，沒有位置可量。新方塊自己的文字（時間）也是新文字，不是比較基準。
3. **T10 Add 表單的錯誤**以「離 Add 按鈕 304 px」被抓到，但原因與 judge 說的「在 Name 欄下」不同；結果一致，理由不同。
4. T10 tree 的案例是 307 px，貼近 200 與 300 之間，不是 612 px（judge 回報的距離來自不同頁面狀態）。

## 誤報檢查

- showcase 的 9 頁 + 數個 step 共 17 次渲染（app-tracker、application-review、bank-reconciliation、data-analytics-dashboard、data-comparison-modal、test-case-management、task-master、kanban-board、feedback-dashboard；click / type / tab 切換）：門檻 200 下 **0 筆 feedback-far**。門檻 0 時最大間距 138 px。
- 第一版曾誤報兩類，已修：modal window 的標題與說明（改成排除 step 開出的 window 與 window caption）；`hbox` 渲染成 `tr`，我先前把所有 `tr` 當資料列而漏掉 Submit 旁的訊息（改成只排除 ZK 的 row / listitem / treerow）。
- 既有輸出：T10 qty=3、T09 booking、T09 無 step、task-master、bank-reconciliation 的 stdout 與 HEAD 逐字相同（diff）。

## 測試

- `test/run-preview-tests.py`：**84 checks，3 failed**（A23、A28、A29d，已知失敗），其餘 81 通過，含新增 **A60**。
- A60 fixture：`feedback-far.zul`（預設 viewport：501 px above，exit 0；`--height 400`：139 px above the viewport，exit 4）、`feedback-near.zul`（錯誤在欄位旁、total 重算：不 fire，並確認 total 確實重算）。新增 `FeedbackFarComposer`、`FeedbackNearComposer`（需 `mvn compile`，target 不進版控）。
- `test/run-regression.py`：0 regressions，3 still quarantined。
- cc_review：ACT 1（layout-audit.js 整支是一個既有的 1600 行匿名函式，每條規則是一個區段，非本次引入）；WARN 為 file 既有風格（單行 if 不加括號、長行）與 `countByKey` unused-param 誤判。

## commit

`28f35b1`
