# preview-zul.py：沒畫到的狀態用 NEXT: 提示（D2 = A）

## Context
3.3.2 vs 3.3.3 的對照（`tasks/zul-writer-ab-runlog.md` §7）顯示：不管規則寫在主檔還是 reference，
寫作 agent 大多不會去 render「選了資料之後」的畫面（8 次只有 2 次），也沒人讀 `preview-guidelines.md`。
S4 old-1 的空白欄位就是只在選了客戶後才看得到的錯。agent 每次都會讀預覽輸出，所以改由
`preview-zul.py` 在需要時直接印一行 `NEXT:`，告訴它下一張該 render 什麼。

## 設計
- **觸發條件**：`CONTROLLERS: executed`，且這次 render 有 `HIDDEN:` 或 `EMPTY:` 項目。
  - 只在 executed 時印：隔離模式下沒有 controller 可預選，`HIDDEN:` 標題本來就已經提示 `--click`。
  - 沒有 `HIDDEN`/`EMPTY` 的頁面輸出完全不變。
- **位置**：`report_success()`（`skills/zul-writer/scripts/preview/cli.py`）在 `emit_empty` 之後、`emit_probe` 之前。
  不能放在 `WARNINGS:` 之後（那裡只允許 `REPORT:`）。
- **內容**（一行，英文）：
  `NEXT: this image shows the page before anything is chosen (N hidden, M empty above). Render the state that fills them: --click for a client-side opener; otherwise preselect the record with the most data in the controller's init, render with --run-controllers, then put it back — and once more with one input the page must reject. See *Rendering the other states* in references/preview-guidelines.md.`
  計數只列出非零的那個。
- 新函式 `emit_next_state(state, controllers_value)` 放在 `preview/findings.py`，沿用 `emit()`（`preview/emit.py`）。
- **JSON report 不加欄位**：`NEXT:` 是由 `hidden`/`empty` 推出的建議，不是新事實；`report.json` 已有這兩個欄位。

## 文件
- `SKILL.md` Step 5 *Other states*：改成「預覽印出 `NEXT:` 要你 render 其他狀態時，照做」+ 原本的觸發條件；輸出區塊表加一列 `NEXT:`。
- `preview-guidelines.md` *Rendering the other states*：開頭加一句說明這行何時出現。
- 版本 3.3.3 → 3.3.4（`SKILL.md`、`marketplace.json`）。

## 測試（`test/run-preview-tests.py`）
- 新 fixture `zulwriter-showcase/src/main/webapp/preview-fixtures/empty-after-controllers.zul`：
  套用既有的 `zwriter.previewfixtures.HeaderComposer`（會成功執行），內含一個空 listbox。
- 新檢查 A36：
  - 帶 `--run-controllers` → 有 `NEXT:`，且在 `EMPTY:` 之後、`WARNINGS:` 之前。
  - 同一頁不帶 `--run-controllers` → 沒有 `NEXT:`。
  - `healthy-page.zul` 帶 `--run-controllers` → 沒有 `NEXT:`。
- 跑完整個 `run-preview-tests.py`，確認其他檢查（特別是 A11 JSON 與 stdout 一致、A32）沒壞。
  執行前先 `mvn compile` showcase，確認 `HeaderComposer` 已編譯。

## 驗證
1. 新的 A36 先寫、先跑，確認失敗，再實作讓它通過。
2. `test/run-preview-tests.py` 全部通過；`test/run-version-consistency.py` 通過。
3. 拿 S4 old-1 的 sandbox（`/Users/Shared/zul-writer-cleanroom/ab/s33-S4-old-1`）實際 render 一次，確認印出 `NEXT:`。
4. （可選，你決定）再跑一輪 cleanroom，看額外狀態畫面是否從 2/8 上升。

## 提交
一個 commit：`feat(zul-writer): prompt for the unreached states after a controller render`；不 push。

## Review（2026-12-17）
- [x] A36 先寫、先跑：失敗（executed + 1 個空 listbox，沒有 `NEXT:`）；實作後通過。
- [x] `test/run-preview-tests.py`：51 checks，0 failed。`test/run-version-consistency.py` 通過（3.3.4）。
- [x] S4 old-1 交付物實際 render：`EMPTY:` 2 個清單之後印出 `NEXT:`（2 empty）。
- [ ] 可選：再跑一輪 cleanroom，看額外狀態畫面是否從 2/8 上升（待使用者決定）。
