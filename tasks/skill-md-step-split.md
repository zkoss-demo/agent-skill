# SKILL.md 拆步驟（GitHub issue #7）

目標：SKILL.md 只留入口；五個步驟的本文各自搬到 `skills/zul-writer/steps/`，只跑一個步驟時只讀那一個檔。
之後的 D33（事先定驗收規格＋獨立驗證）會建立在這個結構上，另寫計畫。

## 原則
- **搬移，不改寫。** 規則文字原樣搬過去；只改跨步驟的引用（「Step 2, guideline 3」→ 連到檔案和小節）。
- 觸發用的 frontmatter `description` 不動。
- SKILL.md 每個步驟留一行摘要和連結，並寫明「執行這個步驟前必須先讀這個檔」。
- 一個步驟依賴另一個步驟的規則時（例如 Step 5 要依 Step 2 的 MVVM binding 規則判斷），在該步驟檔開頭列出要一起讀的檔或小節，不複製文字。

## 結構
```
skills/zul-writer/
  SKILL.md                    frontmatter、Workflow Overview、Run only the steps the request needs、各步驟摘要＋連結
  steps/1-clarify.md          原 Step 1（55 行）
  steps/2-generate-zul.md     原 Step 2（80 行）
  steps/3-validate.md         原 Step 3（39 行）
  steps/4-controller.md       原 Step 4（42 行）
  steps/5-preview-review.md   原 Step 5（211 行）
```
`git archive` 會整個資料夾打包（`make-ab-sandbox.sh`、`loop.py`），新資料夾不需要改打包。

## 項目
- [x] 1. 列出 SKILL.md 內所有跨步驟引用（`Step N` 共 27 處），標出每處搬家後要指向哪個檔、哪個小節
- [x] 2. 建 `steps/` 五個檔，原文搬入；每檔開頭一行說明「這是 zul-writer 的第 N 步，入口在 SKILL.md」和需要一起讀的檔
- [x] 3. SKILL.md 改成入口：保留 Overview 與路由表，每步一段摘要＋「先讀 `steps/…`」
- [x] 4. 更新其他檔案的引用：`references/*.md` 13 處、`scripts/` 6 處、`doc/*.md` 29 處中指向某個步驟的（只改指向位置，不改內容）
- [x] 5. 版本 3.18.0 → 3.19.0（`SKILL.md` 與 `marketplace.json`），`CHANGELOG` 一行
- [x] 6. 靜態驗證（見下）
- [ ] 7. cleanroom 驗證（見下）
- [ ] 8. Review 段記結果；commit（不 push）

## 驗證方式
**靜態（腳本）**
- 所有 Markdown 連結和 `#小節` 錨點都找得到（SKILL.md、steps、references、doc）
- 沒有規則遺失：舊 SKILL.md 的每一行（除了改過的引用）都出現在新 SKILL.md＋steps 中，逐行比對，差異列表
- `python3 test/run-version-consistency.py` 通過；`test/run-preview-tests.py` 等現有測試不受影響（測試不讀 SKILL.md 內容，只在註解提到）

**cleanroom（花 token）**
- 完整流程不退步：T10、I05、S1 用 3.19.0 各跑 1 次，和 NS4 的 3.18.0 結果比（功能 13/13、10/10、14/14；美觀 32.0、31.1、30.0）
- 單一步驟真的省：各 1 次 validate-only、controller-only、preview-only 的請求，從 transcript 確認 agent 只讀 SKILL.md＋該步驟檔，輸出正確；記錄讀入的字數
- launcher：用本機 2.1.0（和 NS4 一樣，才能比較）

## 風險
- agent 只看摘要就動手、沒讀步驟檔 → 摘要寫成「必須先讀」；cleanroom transcript 會檢查有沒有讀
- 完整流程多 5 次讀檔，內容總量不變；單跑一次結果有隨機性，退步要看是否超出 NS4 的範圍再判斷

## Review（進行中，2026-12-22）
- 實作：bad7620（拆檔，3.19.0，tag `loop/v3.19.0`）；dc6a1c0（`sed -i` 規則移回 SKILL.md，3.19.1）。
- 靜態：相對連結 0 個壞掉；舊 SKILL.md 逐行比對，找不到原文的 11 行都是刻意改的引用或版本號；版本一致性測試通過。
- 單一步驟（3.19.0，沙箱 `SS-*-20261222-164357`）：validate-only、preview-only、controller-only 都只讀 SKILL.md＋該步驟檔，沒有改到不該改的檔案。
  - 發現：controller-only 用了 `sed -i ''`，因為那條規則只在 Step 2 → 已移到 SKILL.md（dc6a1c0）。
  - 讀入字數（估計，依檔案字數）：validate ≈ 869+406、controller ≈ 869+371、preview ≈ 869+2,444；舊版每次 5,242。
- 完整流程（3.19.0，`ledger-ns14.json`），對照 3.18.0（`ledger-ns4.json`）：

| 案例 | 功能 3.18.0 → 3.19.0 | 美觀 | P1 |
|---|---|---|---|
| T10 | 13/13 → 13/13 | 32.0 → 31.1 | 0 → 0 |
| I05 | 10/10 → 10/10 | 31.1 → 31.2 | 0 → 0 |
| S1 | 14/14 → 13/14 | 30.0 → 28.0 | 1 → 2 |

  - 三個案例的寫作者都讀了全部 5 個步驟檔。
  - S1 失敗項 F9（沒有明細時按完成，沒有訊息）；P1 之一是「數量改 0 後金額不重算」（排名第 1 的類型）。S1 在 3.17.3 也是 13/14、28.5，在歷史範圍內。
  - 待辦：S1 第二次執行（已啟動，結果寫進 `ledger-ns14.json` 最後一筆）。若網路中斷導致失敗，重跑指令：
    `python3 test/cleanroom/loop.py run S1 --cases-dir tasks/eval-private/loop/regression-cases --ledger tasks/eval-private/loop/ledger-ns14.json --skill-ref loop/v3.19.0 --skill-version 3.19.0 --jar <2.1.0 jar> --jar-version 2.1.0`
- 下一步：S1 結果出來後完成項目 7–8；接著 NS15 試驗計畫 `tasks/acceptance-spec-verifier-pilot.md`（待核准）。
