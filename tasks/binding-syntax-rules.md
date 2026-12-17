# 先教 agent 正確的 binding 語法，再讓 `WARNINGS:` 也提到 binding 問題（3.4.0，未發佈）

## Context
使用者問：寫作 agent 到底知不知道正確的 binding 語法？如果不知道，應該從文件整理出基本規則，讓它一開始就寫對。另外 D11 已決定採選項 A。

**實測結果**（用新 launcher 檢查 21 份 MVVM cleanroom 交付物，再加上本次的 s40）：
- agent 會寫一般的 MVVM：17/21 份完全沒有 binding 問題。
- 錯誤集中在 ZK 註解特有的三條規則：
  - `@command` 寫在 value 屬性上：2 份（pilot2-S1-A 7 處、s33-S4-old-2 5 處）。兩份都是 3.3.3 以前的版本，3.3.3 起 validate 已經會擋（`6515783`），之後沒再出現。
  - `+=` 沒有自己的括號：2 次（s33-S4-old-1；s40-S4-1 寫出後又自己修好）。
  - 字串引號寫成 `\'`：1 份（s34-S4-2，agent 用 python 改檔時留下的）。
- skill 目前**完全沒有教** binding 運算式的語法，只有範例檔。ZK 文件（`zk_mvvm_ref/data_binding/el_expression.md`）有寫：運算子替換表，以及「`+=` 外面要加括號」。
- 本 session 實測（ZK 10.3，用 `ListenersViewModel` 做的探測頁，`--run-controllers` 加新 jar）：

| 寫法 | 結果 |
|---|---|
| `@load(a += ' x')`、`@load(c ? a += ' x' : 'y')` | 拿不到值；跑 ViewModel 時丟出 `loadExpr is null` |
| `@load((a += ' x'))`、`@load(c ? (a += ' x') : 'y')` | 正常 |
| `ne`、`eq`、`ge`、`gt`/`lt` + `and`、`not empty`、`'a'.concat(x)`、`&quot;` 字串 | 正常 |
| `!empty`、`\|\|`、直接寫 `>` | 也正常（不必禁止） |

  之前另外量過：`!=`、`>=` 拿不到值；`==` 頁面建不起來。
  `preview-guidelines.md` 目前對 missing value 的修法寫「改用 `ne`/`ge`」，這對 `+=` 不適用，要更正。

## 作法

### 1. SKILL.md Step 2 加一段「MVVM binding expressions」（約 8 行，緊接在 *Best practices* 之後）
只寫實測過、而且 agent 真的寫錯過的規則，每條附一個正確寫法：
- 註解的格式是 `@load(expr)`、`@bind`、`@save`、`@init`，裡面不寫 `${}`。`key=expr` 是具名參數（command 參數、converter 參數）。所以運算式裡出現沒包起來的 `=`，ZK 會把它當成具名參數，結果是拿不到值或頁面建不起來。
- 比較運算用 `eq`、`ne`、`lt`、`le`、`gt`、`ge`，條件用 `and`、`or`、`not`、`empty`。不能寫 `==`、`!=`、`<=`、`>=`；`<` 和 `&&` 在 XML 屬性裡本來就不合法。
- 串字串時，`+=` 要有自己的括號：`@load((vm.count += ' items'))`、`@load(c ? (n += ' days') : 'Not due')`。要做格式化時，用 ViewModel 的 getter 比較好。
- 字串用單引號，寫在雙引號屬性裡；不要用反斜線跳脫（`\'` 是語法錯誤）。用腳本改檔後，用 `grep "\\\\'"` 檢查有沒有殘留。
- `@command('name', arg=expr)` 只能放在 `onXxx` 事件屬性上；value 屬性用 `@load`、`@bind`、`@save`。
- 最後一行：其他語法用 `search_zk_docs` 查「EL expression data binding」，寫完後 preview 的 `BINDINGS:` 會用 ZK 自己的 parser 再檢查一次。

### 2. `references/preview-guidelines.md`
Binding check 表格的 missing value 修法改成：`+=` 加括號；比較運算換成 `ne`/`ge`/`le`/`eq`；或在 ViewModel 算好。並註明細節見 SKILL.md Step 2。

### 3. D11 A：`WARNINGS:` 也提到 binding 問題
- 在 `scripts/preview/cli.py` 的 `render()`，`check_bindings` 之後，如果有 problem，就在 `warnings` 加一行：`N binding problem(s) — fix them first; see BINDINGS:`。
- 0 problems、skipped、could not check 都不加。exit code 不變。
- JSON report 的 `warnings` 會跟著有這一行（A11 的「JSON 與 stdout 一致」維持成立）。

### 4. 測試（`test/run-preview-tests.py`）
- **A37** 加檢查：broken fixture 的 `WARNINGS:` 有 `3 binding problems` 這一行。**A37b** 加檢查：0-problem 頁的 `WARNINGS:` 沒有 binding 那一行。先改測試、確認失敗，再實作。
- 新 fixture `preview-fixtures/bindings-syntax-ok.zul`：SKILL.md 列出的每一種正確寫法各一個（括號 `+=`、三元裡的 `+=`、`ne`/`ge`/`and`/`not empty`、`concat`、帶參數的 `@command`）。
- **A38**：跑 `--run-controllers`，要求 `CONTROLLERS: executed`、`BINDINGS: 0 problems`，並用 `--probe` 確認至少一個 `+=` label 的文字正確（例如 `2 items`）。這樣 SKILL.md 寫的語法就有回歸測試保護。
- broken fixture 不動（A37 的行號維持）。

### 5. 版本
3.4.0 還沒推送，不升版號。

### 6. 計畫
複製到 `tasks/binding-syntax-rules.md`，完成後補 Review。runlog §10 補一句後續（規則已加入）。

## 驗證
1. 全套預覽測試：用 2.0.0 jar 加 `ZUL_WRITER_BINDINGS_JAR=<新 jar>` 跑，必須全部通過（目前 55 項，加 A38 後是 56）。`test/run-version-consistency.py` 通過。
2. 確認 SKILL.md 每個範例都出現在 `bindings-syntax-ok.zul` 裡，而且 A38 通過。
3. 我啟動的程式全部結束（preview 的 launcher 會自己結束）。

## 提交
- `feat(zul-writer): teach the binding expression rules and flag binding problems in WARNINGS`
- runlog 的補充一起放進這個 commit
- 不 push

## 之後（不在這次範圍）
要確認規則能不能讓 agent 一開始就寫對，需要更多 MVVM 寫作次數（`+=` 的錯大約 10 次出現 1–2 次），列為下一個決策。

## Review（2026-12-17）
- [x] SKILL.md Step 2 新增第 6 項 *MVVM binding expressions*：四條規則，每條附一個正確寫法。
- [x] `preview-guidelines.md`：missing value 的修法改成「`+=` 加括號」；補上 `WARNINGS:` 會重複列出問題數。
- [x] `cli.py`：有 binding 問題時，`WARNINGS:` 加一行 `N binding problem(s) — fix them first; see BINDINGS:`。
- [x] 測試：A37（WARNINGS 與 report.warnings 有那一行）先失敗、實作後通過；A37b（乾淨頁沒有那一行）通過；新增 A38 加 fixture `bindings-syntax-ok.zul`。實作前 A38 就通過，代表教的寫法本來就正確，它的角色是回歸保護。
- [x] 全套：2.0.0 jar 加 `ZUL_WRITER_BINDINGS_JAR` 跑 56/56；版本一致性通過。
- 一處修正：草稿寫「assets/ 範例有這些寫法」，查證後只有 1 個檔案用到，已改成「每種寫法都 render 驗證過」。fixture 名稱也拿掉，因為寫作 agent 讀不到 showcase 裡的檔案。
