# 通用 binding 檢查（D6 = A）：可行性評估委託

狀態：第一層已由 zkidea 實作（PR #160）；skill 端 `BINDINGS:` 區塊已完成（3.4.0，見 `tasks/preview-bindings-block.md`），等 launcher 正式發佈後釘版。

## 為什麼要做
cleanroom 對照（`tasks/zul-writer-ab-runlog.md` §7、§9）裡，交付物的 binding 錯誤 skill 都沒抓到：

| 類別 | 實例（交付物路徑） | 漏掉的原因 |
|---|---|---|
| ① 運算式語法錯 | `/Users/Shared/zul-writer-cleanroom/ab/s34-S4-2/src/main/webapp/payment-allocation.zul` 第 114–122 行 `onChange="@command(\'amountChanged\', item=item)"`；改金額時 ZK 跳「Failed to parse the expression [${\'amountChanged\'}]」 | `@command` 到事件觸發時才解析 |
| ② annotation 放錯屬性 | `s33-S4-old-2`：`selectedItem="@bind(vm.customerChoice) @command('customerChosen')"` | 只有 Python 正規式針對這一種 |
| ③ 指到 template 裡的錯 | `s33-S4-old-1`：按 Allocate 後「loadExpr is null for component <Label …>, attr value at [file:…payment-allocation.zul, line:124]」 | 錯在清單 template 裡，清單空時不會建立 |
| ④ handler 執行錯 | — | launcher 的 `POST /zkau` 是 stub，什麼都不執行 |

逐條補 Python 檢查（原 D4）已被否決：要一個通用、由 ZK 本身判斷的解法。

## 方案（D6 = A：先做第一層）
**第一層：launcher 做整頁 binding 檢查**
- 用 ZK 自己的 parser 讀整頁成 PageDefinition（含 template、未展開分支），對每個 annotation：
  - 用 binder 的運算式解析器編譯 → 抓語法錯；
  - 檢查 annotation 與屬性的組合（例：`@command` 只能放事件屬性）；
  - `--run-controllers` 時把 `vm.xxx`、命令名稱對到實際 ViewModel → 抓不存在的屬性與命令。
- 輸出給 `preview-zul.py`，成為新的 `BINDINGS:` 區塊。

**第二層（之後另決）**：launcher 真的處理 AU，讓事件跑到 server，再加「每個事件觸發一次」模式。

## 委託內容（給 zkidea-b3）
只評估、不實作。回答：
1. 第一層在 launcher 裡做得到嗎？ZK 9、10、11 都要能用；javax 與 jakarta 都要能用。PageDefinition、AnnotationMap、binder 的運算式解析器拿得到嗎？
2. 三個實例 ①②③ 各能不能抓到？
3. 第二層大概要改什麼、多大？
4. 工作量估計、風險，以及 launcher 發版的步驟。

## 回報
（zkidea session 於 2026-12-17 回覆。只評估，launcher 沒有改動。證據、探針原始碼與每個版本的輸出放在 zkidea repo 的 `tasks/binding-check-feasibility/`（本機、git-ignored），重跑方式寫在那裡的 `README.md`。）

### 結論
- **第一層做得到，三個案例都抓到了。** 這是實測結果，涵蓋六個執行環境：ZK 9.6.0.2、10.1.0、11.0.0-Beta 各有 javax，另有 9.6.0.2-jakarta、10.1.0-jakarta、11.0.0-jakarta.FL.20260909。對三份 cleanroom 交付物，六個環境跑出一模一樣的結果。正確的 binding 全部判為 OK，這三頁沒有誤報。
- 原本的 (a)(b) 還要補一條 **(d) 「annotation 缺 `value`」**，否則抓不到案例 ③。
- (a) 不能只靠 parse。**ZK 11.0.0-Beta 會把解析延到第一次求值**，只 parse 的話，所有語法錯在這一版都抓不到；其他五個環境在 parse 階段就會丟錯。
- 量過的作法是：parse 之後，再用一個暫時元件當 context 求值一次，evaluator 要帶頁面的 taglib mapper。這樣六個環境都抓得到語法錯，測試頁上 11 個正常寫法沒有誤報（細節見 §2）。
- 案例 ② 的「錯」，ZK 自己不會報。這一條是 launcher 照 binder 的分派規則**模仿**出來的判斷，ZK 本身並沒有判。是否接受，列為待決 B1。

### 1. 可行性與 class loading（實測）
- 作法：探針做成一個 ZK `Initiator`，對 9.6.0.2 javax 編譯，放上 launcher 的 `--classpath`。它用 `Executions.getCurrent().getPageDefinition(target)` 讓 ZK 自己的 parser 讀整頁，再遞迴走 `ComponentInfo`（含 `<template>` 底下的 `TemplateInfo`），讀 `AnnotationMap`。運算式用 binder 自己的 `BindEvaluatorXUtil.createEvaluator(...)` 編譯。
- **同一個 9.6 javax 編譯出的 class，原封不動在六個執行環境上都能跑**，javax 與 jakarta 都一樣。實際走的是哪一種，以 launcher 使用的 mock request 類別為準，有記錄。launcher 的 hooks 本來就是這種模式（對 9.6 編譯、跑在各版本上），既有的 `ElementLines` 與 `DeclaredListeners` 也已經在讀 `PageDefinition`、`ComponentInfo` 與 annotation。
- **不需要 binder，也不需要 ViewModel 實例。** 第二輪全部在預設的隔離模式（`X-ZK-Preview-Controllers: skipped`）下跑，所以 (a)(b)(d) 不必加 `--run-controllers`。
- 實作時要補的地方（估計，未實測）：
  - hooks 目前只對 `zk` 編譯，要加 `compileOnly zkbind:9.6.0.2`；
  - classpath 上沒有 zkbind，或頁面沒有任何 MVVM annotation 時，回「nothing to check」。MVC 頁的訊號就從這裡來；
  - `<include src>` 要另外讀被引入的頁（只限靜態 `src`）；
  - shadow element（`<apply>`、`<forEach>`）底下的節點這次沒有測。

### 2. 三個案例（實測，六個環境結果相同）
| 案例 | 探針輸出 | 說明 |
|---|---|---|
| ① `s34-S4-2` | 第 114、118、122 行 `[template:model] <decimalbox> onChange=@command attrs{value=[\'amountChanged\'] item=[item]} -> PARSE_ERROR ELException: Failed to parse the expression [${\'amountChanged\'}]` | 錯誤訊息與 runtime 一字不差。在 9.6、10.1、11.0.0-jakarta.FL 上，`parseExpressionX` 本身就會丟這個錯；只有 11.0.0-Beta 要等求值才丟。 |
| ② `s33-S4-old-2` | 第 32、61 行 `selectedItem=@command` → `WRONG_ATTRIBUTE`。**另外多抓到 3 處**：第 117、122、127 行 `[template:model] <decimalbox> value=@command('edited', inv=inv)` | binder 的 `AnnotateBinderHelper.processComponentBindings0` 只在 `onXxx` 屬性上處理 `@command`/`@global-command`；其他屬性只處理 `init/load/bind/save/ref`，其餘一律靜默略過。判斷式直接照抄 binder 的 `isEventProperty`。 |
| ③ `s33-S4-old-1` | 第 124 行 `[template:model] <label> value=@load attrs{inv.overdue ? inv.daysOverdue +=[' days' : '-']} -> NO_VALUE` | 根因不是運算式語法，而是 **ZK 的 annotation parser 把 `+=` 的 `=` 當成具名參數**，於是 `@load` 沒有 `value`，binder 拿到 null，丟出 `loadExpr is null`。光編譯運算式抓不到（沒有東西可編譯），所以需要 (d)。同一行的 `sclass=@load(...)` 正常。 |

三個案例的錯都在 `<template name="model">` 裡，也就是清單為空時首屏不會建出來的地方。改從 PageDefinition 讀，正好解決這一點。

**(a) 的作法（另用一頁測試頁實測，六個環境結果相同）**

測試頁 `exprs2.zul` 有 2 個壞寫法：案例 ① 的 `\'amountChanged\'` 和 `@load(vm.a +)`。另有 11 個正常寫法：`vm.name`、方法呼叫、`self.parent.id`、三元、`empty`、索引、宣告了 taglib 的 `c:cat(...)`、非字面值命令 `@command(vm.next)`、命令參數 `item=item`，以及其他。

| 作法 | 結果 |
|---|---|
| 只 `parseExpressionX` | 9.6、10.1、11-jakarta.FL 抓到；**11.0.0-Beta 一個都抓不到**（延後解析） |
| parse 後用 null context `getValue` | 壞的都抓到，但**正常寫法全部 NPE**（`comp is null`），不能用 |
| parse 後用暫時元件（`new Div()`）當 context `getValue` | 壞的都抓到；正常寫法只剩 `c:cat` 誤報 `Function 'c:cat' not found` |
| 同上，evaluator 改用 `createEvaluator(pageDefinition.getTaglibMapper())` | **六個環境都只標出那 2 個壞寫法，0 誤報** |

- 命令的具名參數（`n=vm.a +`）也要逐一檢查：同樣的作法抓得到（`exprs.txt`）。
- 這次求值的是脫離頁面的暫時元件，變數一律解析成 null，所以**不會呼叫 ViewModel**。
- 還沒量過的：`@converter`／`@validator` 參數、`@template` 運算式、`<?xel-method?>` 自訂函式。實作時要納入測試。

### (c) 對 ViewModel 解析 `vm.xxx` 與命令名（估計，未實測）
- 命令名：`?listeners=json` 已經有現成作法（`DeclaredListeners.commandHandler`）。它用 ASM 讀 ViewModel 的 class 檔來找 `@Command` 方法，**不載入 class**，所以隔離模式也能做，不需要 `--run-controllers`。
- 屬性路徑：只能檢查 `vm.` 開頭的第一段（找 getter 或 field）。template 變數（`inv`、`item`）與更深的路徑，型別要到 runtime 才知道，只能回 `undetermined`。非字面值的命令名（`@command(vm.next)`）也一樣。

### 與 zkidea 既有提案 FR-33 的關係
zkidea `doc/zul_preview_spec.md` 已提案（未實作）`?bindings=json`（FR-33）。它列出**已建出元件**的每個 binding，並給 `templateNotFound` 警告。第一層的差別在於讀的是 **PageDefinition**，涵蓋 template 與沒建出的分支。兩者可以合成同一個端點，也可以分開。列為待決 B2。

### 3. 第二層（估計）
- 現況：`POST /zkau` 只是 stub（`PreviewHttpServer`），而且每次 render 完就立刻結束 session（`AbstractRenderEngine.endSession`，#142，為了不留 ZK 10+ 的 Timer thread）。所以 desktop 活不過第一個 request。
- 要改的部分：
  - session/desktop 改成跨 request 保留，以 cookie 或 dtid 對應，加上逾時回收（重新處理 #142 的 thread 問題）；
  - `POST /zkau` 帶著 body 轉給 ZK 的 `DHtmlUpdateServlet`；
  - 一個 desktop 同時只能有一個 request 執行；
  - controller 逾時與隔離重試，要延伸到 AU request。
- 只有 `--isolation off` 有意義，因為隔離模式下沒有 handler 可跑。
- 「每個事件觸發一次」模式的難處：
  - 每種事件要合成合理的 data（`onChange` 要值，`onSelect` 要選項）；
  - **handler 會跑使用者的程式，有副作用**（寫檔、連 DB、送信）；
  - 事件之間互相影響狀態，順序會改變結果。
- 工作量：真正的 AU 往返約 1.5–3 週；「每個事件跑一次」再加約 1 週（估計）。
- 較小的替代作法：在首屏同一個 execution 裡，用 `Events.sendEvent`/binder 的 `postCommand` 直接觸發。不碰 AU 協定，約 3–5 天（估計）。缺點是跳過了瀏覽器端，`--click` 依然到不了 server。

### 4. 工作量、風險、發版
- 工作量（估計）：
  - 第一層 (a)(b)(d) 加上四版本測試：2–3 天；
  - (c) 再加 2–3 天；
  - skill 端的 `BINDINGS:` 區塊由你們那邊估。
- 風險：
  - 案例 ② 的規則是模仿 binder，未來 ZK 改分派規則時要跟著改。不過 9.6 到 11 都一致（實測）；
  - 求值依賴「暫時元件＋頁面 taglib mapper」。若有 ZK 版本在這種 context 下對正常寫法丟錯，就會誤報，所以每個支援的版本都要納入測試；
  - 誤報率目前只在這三頁和一頁測試頁量過，上線前應該拿 cleanroom 全部交付物和 zkbooks 的 MVVM 範例跑一輪。
- 發版：
  - launcher 的版號綁在 plugin 的 tag 上（`zk-preview-launcher/build.gradle` 的註解，以及 release workflow 會擋版號不一致），所以 **launcher 發版就是一次 plugin 發版**。
  - 照 zkidea `doc/release-procedure.md`：兩個 `build.gradle` 都要 bump，`publishPlugin` → 推 `v<VER>` tag → `Release zk-preview-launcher` workflow 成功。
  - 然後依 `doc/release-launcher-procedure.md`，在 agent-skill 更新 `LAUNCHER_VERSION` 與 `LAUNCHER_SHA256`，**只改這兩個**，`LAUNCHER_URL` 由版號組出。
  - 注意（2026-12-17 更正）：釘值放在哪個檔案，要看分支。
    - `origin/main`：仍在 `preview-zul.py`（1.0.8），與程序文件一致。
    - `zk11-support`：已移到 `skills/zul-writer/scripts/preview/common.py` 第 24–25 行（2.0.0）。
    - 發版時以目標分支實際的檔案為準。`zk11-support` 合併進 main 後，zkidea 的程序文件要跟著改。

### 待決（編號 B1–B3，避免與本文件的 D 編號混用）
- **B1 案例 ② 這類「模仿 binder」的規則算不算「ZK 是裁判」？**
  - 建議接受：規則逐字照抄 binder 的分派條件，而且 ZK 的行為就是「靜默略過」，沒有別的方法可以暴露它。
  - 替代方案：只保留 (a)(d) 這類 ZK 自己會丟錯的檢查。這樣就抓不到案例 ②。
- **B2 端點形式。**
  - 建議：併進 FR-33 的 `?bindings=json`，加一個 `problems` 陣列，並明訂它讀 PageDefinition。
  - 替代方案：另開 `?bindcheck=json`。比較單純，但兩個端點會各自走一次 annotation。
- **B3 第二層。** 建議先做第一層，看 cleanroom 漏網率再決定。若要做，先評估「同一個 execution 內觸發」這個小作法。

### 裁示（使用者，2026-12-17，於 zkidea session）
B1、B2、B3 都依建議：
- **B1：** 接受照抄 binder 分派條件的規則。
- **B2：** 併進 FR-33 `?bindings=json`，加 `problems` 陣列，明訂讀的是 PageDefinition。
- **B3：** 先做第一層，第二層之後再決定。

第一層的實作由 zkidea 進行，會開 branch 與 PR，並先擴大誤報測試範圍。
