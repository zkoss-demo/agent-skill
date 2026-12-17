# preview-zul.py：每次預覽都附上 `BINDINGS:` 區塊（launcher `?bindings=json`）

## Context
cleanroom 交付物裡的 binding 錯誤，validate 和首屏 render 都抓不到：反斜線語法錯、`@command` 放錯屬性、template 裡 `@load` 缺值（`tasks/binding-check-design.md`）。
D6–D9 已決定：讓 launcher 用 ZK 自己的 parser 讀整頁 PageDefinition 來檢查。zkidea 已經做完（PR #160，commit 61cf2ae）。
端點 `GET /<page>.zul?bindings=json` 的格式已經定案。本機有一個還沒發佈的 jar：
`/Users/hawk/Documents/workspace/PLUGIN/zkidea/tasks/launcher-builds/zk-preview-launcher-2.0.0+159-61cf2ae.jar`（sha256 3d097a06…cca0b，已比對）。
skill 這邊要做的是：每次預覽都去問這個端點，把問題印成 `BINDINGS:` 區塊。

## 設計
- **預設就跑，不加旗標。** §9 的教訓是：要 agent 多做一步，它多半不做。這個請求不 render、不跑 controller，成本很低。
- **時機**：在 `render()`（`scripts/preview/cli.py`）裡，capture 完成後、launcher 還活著的時候發請求，作法照 `list_listeners`／`fetch_listeners`（`scripts/preview/listeners.py`）。
  - 頁面 render 失敗（錯誤頁）時不問：錯誤頁本身已經指出錯在哪。
- **判斷 launcher 支不支援，看回應，不看版號**（新版本還沒有正式版號）：
  - 200 且是有 `schemaVersion` 的 JSON → 用它；
  - 400，或 200 但不是 JSON（舊 launcher 會把 query 忽略掉）→ `BINDINGS: skipped — launcher <ver> cannot check bindings`；
  - 500 → `BINDINGS: could not check — <結構化錯誤的 message>`；
  - 其他狀況 → `skipped — <原因>`。
  - 請求失敗永遠不改 exit code，也不算成 warning。
- **新模組 `scripts/preview/bindings.py`**：`fetch_bindings`、`summarize_bindings`、`emit_bindings`。
- **輸出位置**：在 `LAYOUT:` 之前（`report_success()`）。這些是確定的錯，比版面更該先修。格式：
  ```
  BINDINGS: 3 problems (checked the whole page, templates included; no controller ran)
    ! line 114 <decimalbox> onChange=@command: Failed to parse the expression [${\'amountChanged\'}]  [in template]
  ```
  - `mvvm: false` → `BINDINGS: no MVVM annotations — nothing to check`；
  - 0 個問題 → `BINDINGS: 0 problems (...)`。
  - 每個 kind 附一句怎麼修：
    - expressionSyntax：修運算式的寫法；
    - missingValue：annotation 拿不到值，常見原因是 `+=`、`==` 裡的 `=` 被讀成具名參數 → 改寫運算式；
    - misplacedAnnotation：`@command` 要放在 `onXxx` 事件屬性上。
  - 一行說明這個檢查的範圍限制：不檢查 `vm.*` 屬性和命令存不存在、不檢查 `<include>` 進來的頁、不抓要帶資料才會出現的錯。
- **JSON report** 加 `bindings` 欄位：`null` 表示沒問；`{"skipped": why}`；或 `{mvvm, problems[]}`。
- **launcher 版號先不動**：jar 還沒發佈。發佈後另外開一個 commit 更新 `LAUNCHER_VERSION`／`LAUNCHER_SHA256`（`scripts/preview/common.py`）。在那之前，用預設 2.0.0 的人會看到 skipped 那行。

## 文件
- `SKILL.md`：
  - Step 5 輸出區塊表加 `BINDINGS:` 一列：「每個 `!` 都是 ZK 自己判定的錯，先修」；
  - Step 3 那句「validate 管不到 binding」改成指向 `BINDINGS:`。
- `references/preview-guidelines.md`：新增「## Binding check (the `BINDINGS:` block)」一節，寫三種 kind、範圍限制、skipped 與 could-not-check 的意思。
- 版本 3.3.4 → 3.4.0（`SKILL.md`、`marketplace.json`）。
- 計畫複製到 `tasks/preview-bindings-block.md`，完成後補 Review。

## 測試（`test/run-preview-tests.py`）
- 新 fixture，放在 `zulwriter-showcase/src/main/webapp/preview-fixtures/`：
  - `bindings-broken.zul`：一個 MVVM 頁面，三種錯各一個，其中一個放在 `<template>` 裡；
  - 沿用一個正確的 MVVM fixture 當無誤報對照，加一個 MVC fixture 測 `mvvm:false`。
- 新增檢查（A37 系列）：
  - **A37** broken 頁印出 3 個 `!`，kind、行號、`[in template]` 正確，區塊在 `LAYOUT:` 之前；JSON report 的 `bindings.problems` 有 3 筆，exit code 不變；
  - **A37b** 正確的 MVVM 頁印 `0 problems`；MVC 頁印 `nothing to check`；
  - **A37c** 用舊 jar（`~/.cache/zul-writer/launcher/2.0.0/`）跑 → `BINDINGS: skipped — … cannot check bindings`，其餘輸出不變；
  - **A37d** render 錯誤頁不印 `BINDINGS:`。
- 先寫測試、確認失敗，再實作。全套用新 jar 跑：
  `ZUL_WRITER_LAUNCHER_JAR=<新 jar> uv run -q --with playwright==1.59.0 python test/run-preview-tests.py`
  - 既有檢查（A11 JSON 與 stdout 一致、A29 listeners、A36 NEXT）要全部通過；
  - 再用 2.0.0 jar 全套跑一次，確認舊 launcher 下沒有東西壞掉。

## 驗證
1. 上面兩輪全套測試都通過；`test/run-version-consistency.py` 通過。
2. 用新 jar 實際預覽三份 cleanroom 交付物，必須各自印出 zkidea 回報的行號：
   - `s34-S4-2`：114／118／122；
   - `s33-S4-old-2`：32／61／117／122／127；
   - `s33-S4-old-1`：124。
   - 另外拿 `s34-S4-1`、`s33-S4-new-1` 確認印出 0 problems。
3. 我啟動的 server 和背景程式全部停掉。

## 提交
一個 commit：`feat(zul-writer): report binding problems from the launcher on every preview`，不 push。
cleanroom 再跑一輪，確認寫作 agent 看到 `BINDINGS:` 會去修（sandbox 需要帶入新 jar），列為完成後的待決事項，不在這次的範圍內。

## Review（2026-12-17）

**實作與計畫的差異**
- 全套測試改成兩輪：
  - 一輪用釘住的 2.0.0 jar 跑全部，加上 `ZUL_WRITER_BINDINGS_JAR` 指向新 jar，讓 A37 系列有支援端點的 launcher 可以測；
  - 另一輪全部用新 jar。
  - 原因：新 jar 是沒有發佈的 build，版號認不出來。依版號啟用的功能（listeners、classpath file、zk.xml）在它身上會被關掉，所以全部用新 jar 跑時，A23/A28/A29/A29b/A29c/A34 會失敗。這 6 項跟本次改動無關，正式發佈並釘版後就會消失。
- A1、A3 的區塊順序期望值加上 `BINDINGS`：它出現在每個成功 render 的頁面，位置在 `CONTROLLERS` 之後、`LAYOUT` 之前。

**實測**
- A37、A37b、A37c 先寫，實作前確認失敗；A37d 是防呆檢查，實作前本來就通過。實作後 4 項全過。
- 2.0.0 jar 全套：55/55 通過。新 jar 全套：49/55，失敗的 6 項見上一節。
- `run-version-consistency` 通過（3.4.0）。
- 用新 jar 預覽 cleanroom 交付物：

| 交付物 | 預期 | 實際 |
|---|---|---|
| s34-S4-2 | 114/118/122 | 114/118/122 |
| s33-S4-old-2 | 32/61/117/122/127 | 32/61/117/122/127 |
| s33-S4-old-1 | 124 | 124 |
| s34-S4-1 | 0 | 0 |
| s33-S4-new-1 | 0 | 0 |

- **更正文件裡的一個說法**：原本寫「`==` 和 `+=` 一樣會被讀成具名參數」，實測不對：
  - `!=`、`>=`、`+=` 頁面照常 render，`@load` 默默拿不到值，`BINDINGS:` 會抓到；
  - `==` 會讓頁面直接建不起來（`Illegal annotation`），首屏 render 就會報錯；
  - `eq` 正常。
  - 文件已改成實測的結果。

**待辦**
- launcher 正式發佈後，更新 `scripts/preview/common.py` 的 `LAUNCHER_VERSION`、`LAUNCHER_SHA256`，並拿掉測試對 `ZUL_WRITER_BINDINGS_JAR` 的依賴。
- cleanroom 再跑一輪，確認寫作 agent 看到 `BINDINGS:` 會去修（待決）。
