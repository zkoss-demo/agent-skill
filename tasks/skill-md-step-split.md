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
- [ ] 1. 列出 SKILL.md 內所有跨步驟引用（`Step N` 共 27 處），標出每處搬家後要指向哪個檔、哪個小節
- [ ] 2. 建 `steps/` 五個檔，原文搬入；每檔開頭一行說明「這是 zul-writer 的第 N 步，入口在 SKILL.md」和需要一起讀的檔
- [ ] 3. SKILL.md 改成入口：保留 Overview 與路由表，每步一段摘要＋「先讀 `steps/…`」
- [ ] 4. 更新其他檔案的引用：`references/*.md` 13 處、`scripts/` 6 處、`doc/*.md` 29 處中指向某個步驟的（只改指向位置，不改內容）
- [ ] 5. 版本 3.18.0 → 3.19.0（`SKILL.md` 與 `marketplace.json`），`CHANGELOG` 一行
- [ ] 6. 靜態驗證（見下）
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
