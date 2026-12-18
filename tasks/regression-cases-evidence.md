# 回歸案例 S1、S4 的準備與 func 腳本修正（證據）

日期：2026-12-18，branch `improvement-loop`。沒有啟動任何 writer run，沒有動 `tasks/eval-private/loop/ledger.json`。

## 1. 案例目錄

`tasks/eval-private/loop/regression-cases/`（在 gitignore 的 `tasks/eval-private/` 之下，不進 git，也不在 `loop/cases/`，所以 `loop.py next/status` 的練習案例不受影響）：

- `S1-purchase-order/`、`S4-payment-allocation/`，各有 `brief.md`、`criteria.md`、`func.py`。
- **brief 來源**：舊 harness 的 `make-ab-sandbox.sh <scenario.md> A <run>` 直接把 `tasks/eval-private/ab/scenarios/S*.md`（去掉 `<!-- pattern -->` 行）加上固定的 "Technical setting" 段落寫成 `BRIEF.md`。`loop.py` 的 `write_session` 呼叫同一支 `make-ab-sandbox.sh`，傳入 `brief.md`，所以 `brief.md` 就是 scenario 檔原樣複製（含 pattern 行），已用 `diff` 確認 S1 相同，writer 看到的內容與舊 A 組相同。這些 scenario 沒有 mockup.png。
- `criteria.md`：複製自 `tasks/eval-private/ab/criteria/S*.md`。
- `func.py`：薄 wrapper，往上找 `test/cleanroom/ab_judge_lib.py` 後以 `runpy` 執行 `test/cleanroom/func-S1.py`／`func-S4.py`，所以只有一份腳本原始碼（tracked）。已用 wrapper 對 e2e-S4 交付物實跑，12/12。
- **旗標**：`loop.py` 已有 `--cases-dir` 與 `--ledger`，不需改 runner。
  `uv run python test/cleanroom/loop.py status --cases-dir tasks/eval-private/loop/regression-cases --ledger tasks/eval-private/loop/ledger-regression.json` 列出 S1、S4，各 0 runs，狀態 open，且沒有建立 ledger 檔。

## 2. 標籤比對修正（commit `120bff2`）

根因（已重現）：e2e-S4-test 交付物的付款清單欄位叫 `Payment Document No`，`ab_judge_lib.Grid.col` 只接受「相等或開頭相同」，所以 F1 找不到欄位、`F2–F12` 的客戶掃描也失敗，12 項全部 untestable。

改動，只在共用的 `test/cleanroom/ab_judge_lib.py` 與兩支 func 的按鈕 pattern：

- `Grid` 的表頭查找與 `Grid.col`：改為「名稱的字詞完整出現在文字中」（忽略大小寫、標點），順序為相等、開頭相同、含字詞；表頭查找取最短的（最接近的）。
- `_FIND`（`field`、`value_after` 用）：原本的相等、短後綴兩層之後，加第三層「含標籤字詞且最多多 3 個字」。
- `func-S4.py` 的 Allocate、`func-S1.py` 的 Complete、Save 按鈕：`^\s*x\s*$` 改為 `\bx\b`。
- 各項目檢查的內容不變。S2/S3/S5 沒有 func 腳本；T/I 案例的 func.py 只 import 這個 lib 的 `button_enabled` 等函式，不用被改的 `Grid`、`field`，不受影響。

## 3. 舊交付物上的前後對照（measured）

交付物複製成新名字再用 `judge-env.sh` 起 jetty（`rc-S4-e2e`、`rc-S4-n11`、`rc-S1-n11`、`rc-S4-wrap`，在 `/Users/Shared/zul-writer-cleanroom/` 下，未刪除任何東西）。

| 交付物 | 前（HEAD~1 腳本） | 後（`120bff2`） |
|---|---|---|
| S4 `loop/e2e-S4-test`（欄位叫 Payment Document No） | 0 pass / 0 fail / 12 untestable（F1 找不到欄位，F2–F12 客戶掃描失敗） | 12 pass / 0 / 0 |
| S4 `ab/n11-S4-A` | 12 pass / 0 / 0 | 12 pass / 0 / 0 |
| S1 `ab/n11-S1-A` | 14 pass / 0 / 0 | 14 pass / 0 / 0（改 Save 按鈕後再跑一次也是 14） |

限制：只有一份 S1 交付物，S1 本來就沒有嚴格比對的失敗，所以 S1 只證明沒有退步，沒有證明修正有效。所有 jetty 已用 PID 停掉，連接埠 8451、8452、8461、8471 都已確認沒有監聽。（8453 被別的程序占用，不是我啟動的，沒動。）

## 4. 基準分數

來源：`tasks/zul-writer-ab-runlog.md`（`tasks/eval-private/RESULTS.md` 與 `runs/` 沒有 S1、S4 的分數）。分數來自 Opus 評審，impeccable 提示詞在期間改過（§7 之後用新提示詞），舊表不能完全對比。

| 案例 | 功能項最佳 | impeccable 最佳 | 來源 |
|---|---|---|---|
| S1 | 14/14（多次，例如 §7 new、§9 兩次） | 28/40（§7 s33 S1 old-1、new-1；P0/P1 = 0/2、0/1） | runlog §7、§9 |
| S4 | 12/12（§7 new、§9 S4-1、§10 兩次） | 31/40（§10 s40-S4-2，用未發佈 launcher，LISTENERS 關閉）；用已發佈組合的最佳是 30/40（§9 S4-1、§10 S4-1） | runlog §7、§9、§10 |

補充：e2e-S4-test（skill 3.4.0）impeccable 29/40，P0/P1 = 0/0；它的功能項因本次修掉的缺陷是 0/12，修正後重跑同一份交付物是 12/12。回歸比較 S4 功能項請用 12/12 當基準，不要用 e2e-S4-test.result.json 裡的 0/12。

## 5. 測試

- `uv run --with pytest python -m pytest test/cleanroom/test_loop.py -q`：33 passed。
- `cc_review.py --diff HEAD`：只涵蓋 Java/TS/JS，對這次的 `.py` 變更檢查 0 個檔案，無 findings。

## 6. Commit

- code：`120bff2` fix(cleanroom): match labels, headers and buttons in func-S1/S4 by their words
- 這份證據檔另外一個 commit（見 `git log`）。沒有 push。

## 7. 備註

- `e2e-S4-test.result.json` 的功能項 0/12 是腳本缺陷，不是交付物問題；我沒有改 ledger。
- 回歸案例的 `ledger-regression.json` 會在第一次 run 時才建立。
