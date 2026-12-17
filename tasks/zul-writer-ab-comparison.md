# zul-writer 有無對照實驗計畫（同一模型，A/B）

狀態：**pilot（S1、ZK 11 的 S4）完成；第一階段的題目與功能腳本已定稿（2026-12-16），第一階段待使用者指示開跑**
建立：2026-12-15　更新：2026-12-17
執行結果與記錄：[`zul-writer-ab-runlog.md`](zul-writer-ab-runlog.md)

## 0. 要回答的問題

在**同一個模型、同一份需求、同一個專案環境**下，唯一差別是「有沒有 zul-writer skill」時，
產出 ZK 頁面的過程與結果差多少？

- 受測模型：Sonnet 5.5，兩組相同。
- A 組（skill）：sandbox 內附 `.claude/skills/zul-writer/` 副本，BRIEF 開頭點名使用 zul-writer skill。
- B 組（baseline）：同一個 sandbox，沒有 skill，BRIEF 不含那一句。
- 因為 A 組點名了 skill，本實驗**不量**「skill 會不會自己被觸發」，只量「用了 skill 之後差多少」。
- 模擬企業使用者：部署到 Tomcat 等大型 server，**本機無法預覽 ZUL**。兩組都只能 `mvn -o compile`；
  A 組能用 skill 內附的 preview，這本來就是 skill 提供的價值。

## 1. 名詞（全文統一使用）

| 名詞 | 意思 |
|---|---|
| **需求驗收標準** | 情境描述裡**明文寫了**的要求，逐項判定通過或不通過。分功能項（F）與畫面項（V） |
| 　└ 功能項（F） | 操作後的行為，例如「改數量後總額立即更新」 |
| 　└ 畫面項（V） | 描述裡明文要求、看畫面就能判斷的事，例如「四種 Credit Status 外觀明顯不同」 |
| **需求驗收通過率** | 通過的項數 ÷ 總項數，功能項與畫面項分開列 |
| **美觀與易用分數** | `impeccable critique` 的原始分數，滿分 40，不換算 |
| **過程錯誤** | 寫作過程中出現、後來可能被自己修掉的錯誤：編譯失敗、ZUL 解析錯誤、render 錯誤。**不計分**，只寫在備註（D16） |
| **交付殘留錯誤** | 最終交付物在評審環境中仍存在的錯誤：頁面載入失敗、runtime exception。需求中的「錯誤數」以這一項為準（D16） |
| **評審環境** | 評審用來實際執行交付物的 jetty（§4.1） |
| **評審 agent** | 判定畫面項與執行 impeccable 的 agent，Opus 5.5，與寫作 agent 完全分開（§4.3） |

情境描述沒寫、但屬於一般外觀品質的事（金額靠右、必填標示、選取狀態、1366×768 不截斷），
不列入需求驗收標準，由美觀與易用分數處理，不重複計分。代價：這類問題不逐項追蹤，只反映在總分與 impeccable 的缺陷清單裡。

## 2. 素材與受測環境

### 2.1 情境（examiner-only，`tasks/eval-private/` 已被 gitignore）

5 個 iDempiere / ERP 情境，只給文字描述；需求驗收標準只給評審。
**一個階段只測一種 pattern**，避免把 pattern 的差異誤當成情境的差異。

| 情境 | 檔案 | Pattern | 主要考點 | 階段 |
|---|---|---|---|---|
| S1 Purchase Order | `ab/scenarios/S1-purchase-order.md` | MVVM | 表頭＋明細、連動計算、狀態鎖定（版面重） | 一 |
| S2 Business Partner lookup | `ab/scenarios/S2-business-partner-lookup.md` | MVVM | 搜尋條件、分頁、主從分頁籤 | 另議 |
| S3 Physical inventory | `ab/scenarios/S3-physical-inventory.md` | MVVM | 連動下拉、表格內編輯、未存變更確認 | 二 |
| S4 Payment allocation | `ab/scenarios/S4-payment-allocation.md` | MVVM | 金額分配運算與驗證（操作重） | 一 |
| S5 Approval inbox | `ab/scenarios/S5-approval-inbox.md` | MVC | 清單＋詳細、動作後的清單狀態 | 另議 |

第一階段用 S1＋S4（D14）：S1 版面重、S4 操作重，兩者合起來版面與操作都測得到。
第一階段選 MVVM：binding 寫錯可以通過編譯、要打開頁面才看得到，最能看出「不能預覽」的代價。
MVC 是否另開一個階段，看第一階段結果再定。

需求驗收標準：`ab/criteria/S*.md`。

### 2.2 受測者的 sandbox

是一個 **Maven webapp 專案**，由 `test/cleanroom/make-ab-sandbox.sh` 產生在 repo 外
（2026-12-17 起為 `/Users/Shared/zul-writer-cleanroom/ab/<run>`，可用 `CLEANROOM_ROOT` 改；之前在 `~/Documents/workspace/zul-writer-cleanroom/ab/<run>`）。
必須在 `$HOME` 之外：Claude Code 會讀工作目錄每一層上層的 CLAUDE.md，放在 `$HOME` 底下會讀到 `~/.claude/CLAUDE.md`（執行記錄 §2 第 1 點）。sandbox 內容：

- `pom.xml`：war packaging，ZK `11.0.0-Beta-Eval`（zkmax、zuti、zhtml、zkcharts），Java 11；**移除 jetty plugin**，artifactId 改成中性的 `erp-ui`
- `src/main/webapp/WEB-INF/web.xml`、`zk.xml`：從 showcase 原樣複製
- 空的 `src/main/webapp/`、`src/main/java/erp/`
- `BRIEF.md`：情境描述＋統一的技術設定段落（ZK 11.0.0 Beta、pattern、無 DB、1366×768、部署到 Tomcat、本專案沒有 server）
- 只有 A 組：`.claude/skills/zul-writer/`：從 git 的固定 commit 取出的副本，不從工作目錄複製，也不是 symlink。預設是 tag `v3.3.2`（2026-12-17 起；之前的 pilot 用 `v3.2.0`），版本號不符就拒絕建立；實際用的 commit 記在 sandbox 旁的 `<run>.skill-ref`。被 gitignore 的執行期快取（`assets/utility-classes/`）不會帶進去，和使用者從 release 安裝的狀態相同
- 已驗證：兩組除了 skill 目錄與專案路徑之外完全相同；`mvn -o compile` exit 0

## 3. 量測維度

**原則：程式碼不給任何評審 agent 看。** 程式碼只被評審環境編譯、執行；所有 AI 判斷只看截圖，避免從寫法認出組別。

| # | 維度 | 指標 | 評審依據 | 誰判定 |
|---|---|---|---|---|
| 1 | 時間 | 總耗時 | 執行結果的 `duration_ms` | 腳本 |
| 2 | （不計分） | 過程錯誤：只當備註，說明自我檢查抓到了什麼（D16） | transcript 的 tool result | 腳本 |
| 3 | 錯誤 | 交付殘留錯誤次數 | 評審環境的 server log、瀏覽器 console、ZK 錯誤視窗 | 腳本 |
| 4 | token | input / output / cache read / cache write、總成本 USD | 執行結果的 `usage`、`total_cost_usd` | 腳本 |
| 5 | 符合預期 | 需求驗收通過率：功能項 | Playwright 在評審環境操作頁面後的 DOM 狀態 | 腳本 |
| 6 | 符合預期 | 需求驗收通過率：畫面項 | Playwright 在評審環境截的圖 | 評審 agent |
| 7 | 符合預期 | 美觀與易用分數（/40）、P0–P3 缺陷數 | 同上截圖（初始畫面＋功能腳本跑出的關鍵狀態） | 評審 agent 執行 impeccable |

**成本的 cache 條件（D19）**：同一對 A/B 同時開跑，兩組的第一回合都沒有可用的 cache。否則先跑的一組要整份寫入系統提示，後跑的可以讀前一組寫的 cache，差約 0.03 USD（`tasks/zul-writer-skill-cost.md` §2.2）。

transcript 全部保留，供報告 §5 引用具體例子；工具呼叫次數、render 次數等過程細節不另列為維度——成本已由 token 量到。

### 3.1 美觀與易用分數的計算

- `impeccable critique` 原生輸出是 Nielsen 10 項啟發式、每項 0–4 分，總分 /40。
  **直接用原始總分（/40），不換算**（原本換算成 1–10，2026-12-16 依使用者指示取消）。若評審把某項判為不適用，寫成「總分/實際滿分」。另外記 P0–P3 缺陷數量。
- 只用 impeccable 的評分標準（`critique-rubric.md` 與 `critique.md` 的 P0–P3 定義，內容見 §3.2），不跑完整的 `critique` 流程：
  完整流程會讀原始碼、跑 detector，違反「評審只看截圖」（執行記錄 §2 第 4 點）。工具：`test/cleanroom/judge-score.sh`。
- 每次評分都在**全新、空的目錄**執行：critique 會讀取 `.impeccable/critique/` 的前次紀錄並做趨勢比較，共用目錄會互相影響。
- 評分可信度檢查：
  - **negative control**：用一個刻意做差的頁面（全部欄位疊在一個 vbox、沒有分組、沒有對齊）評分，必須明顯低於所有正式產出；做不到，這一輪分數作廢。
  - **重測一致性**：挑 2 份產出各評兩次，差距超過 1 分就在結果中標註評分雜訊的大小。
  - 人工抽查 2 份作為最後一道把關：skill 的 Step 5 是 AI 看圖，impeccable 也是 AI，兩者可能有同樣的盲點。

### 3.2 impeccable 評分標準的內容

**檔案在哪裡**：不在本 repo。impeccable 是安裝在本機的個人 skill（版本 4.13.16），檔案在
`~/.claude/skills/impeccable/reference/critique-rubric.md` 與同目錄的 `critique.md`。
`judge-score.sh` 每次評分時把 `critique-rubric.md` 全文，加上 `critique.md` 裡「Issue Severity」那一段，
合成一份 `rubric.md` 放進評審的空目錄。impeccable 升級後內容可能改變，所以正式評分期間不要更新它；報告註明版本。

**`critique-rubric.md` 有三部分，評審只被要求用第二部分打分**：
1. Cognitive Load Assessment（認知負擔 8 項檢查）：不計分。
2. **Heuristics Scoring Guide（Nielsen 10 項啟發式，各 0–4 分）：總分就是美觀與易用分數。**
3. Persona-Based Design Testing（5 種使用者角色走一遍）：不計分。

第 1、3 部分仍在評審讀到的檔案裡，可能影響它寫出的缺陷，但不直接進分數。

**10 項啟發式**（每項 0 分 = 完全沒有，4 分 = 非常好；原文要求「4 分是真的優秀，不是夠用」）：

| # | 名稱 | 看什麼 | 0 分 | 4 分 |
|---|---|---|---|---|
| 1 | Visibility of System Status（系統狀態看得見） | 操作後有沒有回饋：載入中、儲存成功、驗證訊息、目前位置 | 沒有回饋，使用者只能猜 | 每個動作都有確認，進度隨時看得到 |
| 2 | Match Between System and Real World（用使用者的語言） | 用詞是否是業務用語、資訊順序是否符合直覺 | 滿是技術術語 | 全篇都是使用者熟悉的說法 |
| 3 | User Control and Freedom（使用者能退出、能復原） | 取消、復原、清除選取、回到安全狀態 | 卡住，只能重新整理 | 到處都能取消、復原、返回 |
| 4 | Consistency and Standards（一致性） | 同一件事是否同一個詞、同一種外觀、同一種操作 | 像好幾個產品拼起來 | 整體一致、行為可預期 |
| 5 | Error Prevention（事先防錯） | 限制輸入範圍、合理預設值、破壞性動作前確認 | 很容易出錯，沒有任何防護 | 透過限制幾乎不可能出錯 |
| 6 | Recognition Rather Than Recall（看得到就不用記） | 選項、說明是否就在畫面上，不必記住前一步 | 要記住路徑與指令 | 一切都找得到，不用記 |
| 7 | Flexibility and Efficiency of Use（熟手的捷徑） | 快捷鍵、批次操作、自訂 | 只有一條固定路徑 | 多種路徑、進階功能 |
| 8 | Aesthetic and Minimalist Design（簡潔、有層次） | 只顯示必要資訊、視覺層次清楚、沒有裝飾雜訊 | 所有東西搶注意力 | 每個元素都有存在理由 |
| 9 | Help Users Recognize, Diagnose, and Recover from Errors（錯誤訊息幫得上忙） | 錯誤訊息是否白話、指出哪裡錯、建議怎麼改、不清空已輸入內容 | 只有錯誤代碼或什麼都沒有 | 指出問題、建議修法、保留使用者的輸入 |
| 10 | Help and Documentation（說明） | 情境說明、提示、文件好不好找 | 完全沒有說明 | 在需要的時候給對的說明 |

`critique.md` 補充：多數真實介面落在 20–32/40。只有某項確實不適用於這類頁面時才能標成不適用，總分改寫成「總分/實際滿分」（例如 24/32）。

**缺陷嚴重度**（`critique.md`）：
- **P0（阻擋）**：無法完成任務。
- **P1（重大）**：造成明顯困難或混淆，上線前要修。原文的判斷法：使用者會為這件事聯絡客服，就至少是 P1。
- **P2（輕微）**：令人困擾，但有變通方法。
- **P3（打磨）**：修了比較好，對使用者沒有實際影響。

**本實驗對原始標準加的規則**（寫在 `judge-score.sh` 的提示詞，不在 impeccable 檔案裡）：
- 只看截圖判斷，不猜截圖看不到的行為。
- **範圍（D17）**：需求沒要求的功能（例如全選、自動分配、排序、復原、說明提示）沒做不扣分、不列缺陷，改列在 `suggestions`。
  這會影響第 3、7、10 項：照原始標準，沒有復原、捷徑、說明會被扣分；本實驗只在需求有要求時才扣。
- 頁面壞掉導致某項看不出表現時，不能標成不適用，要依看到的情況給分。

## 4. 評審方式

### 4.1 評審環境

評審把兩組的最終產出各複製一份，加回 jetty 後啟動，跑 Playwright 功能腳本並截圖。
**render 一律用 jetty，不用 `preview-zul.py`**：那是 A 組的工具，用它評分會偏向 A；
jetty 比較接近企業使用者真正部署的 server。兩組使用同一套腳本、同樣的 viewport（1366×768）與截圖流程。

### 4.2 功能腳本怎麼找元素

交付物的 DOM 事先未知，腳本**只用畫面上看得到的文字與角色**找元素（按鈕文字、欄位標籤、表頭），不依賴 id。
找不到元素時該項記為「無法測」，由評審人工操作補判，並在報告中計數——找不到元素本身也反映標籤是否照需求命名。

- **輸入方式**：逐字輸入、離開欄位後等 ZK 回應，不用 `fill()`（`fill()` 讓同一頁面重跑結果不一致；執行記錄 §2 第 3 點）。
- **預期值從頁面推算**：交付物的樣本資料事先未知，`func-S4.py` 先讀出頁面上的資料再推算預期數字（執行記錄 §4）。
- **server 錯誤**：ZK 以錯誤圖示的訊息框顯示未處理的 exception，也算交付殘留錯誤。項目進行中出現 server 錯誤判不通過；因 server 錯誤而跑不到的項目也判不通過，不算「無法測」（執行記錄 §5）。

### 4.3 評審 agent 的獨立性

- 與兩組寫作 agent **完全分開**：模型不同（Opus 5.5 對 Sonnet 5.5），在不同的 session 裡執行，看不到 transcript 和原始碼，只拿到截圖與題目。
- 兩組用**同一個評審設定**：同一個模型、同一份 prompt 範本、同樣的輸入格式。唯一變動的是截圖本身。
- **每一次評分都開一個新的 session**，避免後面的分數以前一份為基準。順序打亂、A/B 交錯，檔名改成隨機代號。
- 評審 session 只有 Read 工具、無法列目錄，所以 prompt 要列出每張截圖的檔名（執行記錄 §2 第 5 點）。

## 5. 執行步驟

- [x] 5 個情境描述與需求驗收標準 → `tasks/eval-private/ab/`
- [x] sandbox 腳本 `test/cleanroom/make-ab-sandbox.sh` → 已驗證：兩組除了 skill 目錄與專案路徑之外完全相同；A 組 SKILL.md 1 份、B 組 0 份；pom 無 jetty；`mvn -o compile` exit 0
- [x] 調整素材：S2 改成 MVVM；驗收標準檔改用 §1 名詞並刪去所有「隱」項（含 S4、S5 各一條隱的功能項）；sandbox 腳本在 A 組 BRIEF 開頭加 "Use the zul-writer skill for this task."
- [x] runner `test/cleanroom/run-ab.sh`：`env -i` 空環境＋獨立設定目錄 `zul-writer-cleanroom/.claude-config`（需手動 `/login` 一次）、任何一層上層目錄有 CLAUDE.md 就拒絕執行、JDK 17、`DO_NOT_TRACK=1`、`bypassPermissions`、安全上限 30 分鐘（pilot 最長 3 分鐘）→ 已驗證：看不到 `~/.claude/CLAUDE.md`、memory、個人 skill、Orca plugin、MCP；只剩兩組相同的內建 skill 與帳號 email
- [x] 評審工具（S1）：`judge-env.sh`（jetty）、`func-S1.py`＋`ab_judge_lib.py`（Playwright 1.59.0）、`judge-score.sh`（只看截圖的評審 session）、`ab-metrics.py`（維度 1、2、4）、negative control 頁面
- [x] Pilot：S1 兩組各 1 次 → 結果見執行記錄 §1
- [x] 題目加難（D14）：S1 補 F11–F14、S4 補 F9–F12（從描述逐句拆出），在看到第一階段結果前定稿 → 執行記錄 §4
- [x] 評審工具（S1 加難、S4）：`func-S1.py` 擴充到 F14、新增 `func-S4.py` → 已驗證，見執行記錄 §4
- [x] 固定 A 組的 skill 版本為 tag `v3.2.0` → 已驗證：副本與 `git archive v3.2.0` 逐檔相同；指定 3.1.0 的 commit 時腳本拒絕建立（之後改為 `v3.3.2`，見 §2.2）
- [x] ZK 11 pilot：S4 兩組各 1 次，確認工具能用（結果見執行記錄 §5）
- [x] 第二次 pilot（skill 3.3.2）：S1、S4 兩組各 1 次 → 結果見執行記錄 §6；成本分析工具 `test/cleanroom/ab-cost.py`，分析見 `tasks/zul-writer-skill-cost.md`
- [x] skill 3.3.3（D20）：validate 擋下寫在非 `on*` 屬性的 `@command`（`6515783`）；掃描專案時略過隱藏目錄（`b36493c`）；NS10 改為修正 `clipped-text` 對省略號標題的漏報（`9f4dac6`，原本的「2px 以內不報」會藏住真的截斷，見 `tasks/zul-writer-skill-cost.md` §3）。3.3.3 另含另一個 session 的條件段落外移（`459ab8b`，`tasks/skill-md-conditional-split.md`）
- [x] 用 3.3.3（`9f4dac6`）再跑一次 S1、S4 的 A 組確認 → 執行記錄 §8
- [x] tag `v3.3.3` 打在 `9f4dac6`（D22 A），`make-ab-sandbox.sh` 預設改為 `v3.3.3`。HEAD 已是另一個 session 發的 3.3.4（`019f32c`，render 後提示 `NEXT:`），沒有確認過，所以 tag 不打在 HEAD
- [ ] 第一階段：S1、S4 × 2 組 × 3 次 = 12 runs，每對 A/B 同時開跑（D19），A 組用 skill 3.3.3
- [x] ~~skill 改進完成後，只重跑 A 組 6 次（D13）~~：改為先改 skill（3.3.0，`tasks/zul-writer-state-review.md`），第一階段直接用新版本，不再另外重跑 A 組
- [ ] 依 §7 格式寫報告；可公開的摘要寫進 `doc/`

## 6. 已知殘留風險

- B 組可能自己想辦法預覽（下載 jetty、寫 embedded server）。不禁止，但會從 transcript 記錄下來，因為真實使用者的 agent 也可能這麼做。
- 功能腳本靠畫面文字找元素，交付物用了不同的標籤文字時會落到「無法測」，需要人工補判（§4.2）。
- 截圖只拍到某一刻的狀態，評審可能誤判。例如被拒絕的輸入值還留在欄位中、金額沒變，兩組評審都判成「畫面與資料不一致」的 P1（執行記錄 §2 第 8 點）。兩組同樣受影響，當作評分雜訊。

## 7. 報告格式

報告寫在 `tasks/zul-writer-ab-results.md`（完整版，含 examiner-only 細節），可公開的摘要另存 `doc/`。

```markdown
# zul-writer 有無對照：第 N 階段結果

## 1. 結論（3 行內）
- 一句話：A 組在哪些維度明顯較好／較差／看不出差別
- 最大的差異是什麼，代價是什麼（例如多花多少 token 換到多少通過率）

## 2. 總表
每格為 3 次的「中位數（最小–最大）」。判讀欄：A 較好／B 較好／看不出差別
（兩組範圍重疊即為看不出差別）。列依 §3 的維度編號。

| 情境 | # | 指標 | A 組 | B 組 | 判讀 |
|---|---|---|---|---|---|
| S1 | 1 | 總耗時（分） | | | |
| S1 | 2 | 過程錯誤（不計分，寫備註） | | | — |
| S1 | 3 | 交付殘留錯誤（次） | | | |
| S1 | 4 | token 總量（k）／成本（USD） | | | |
| S1 | 5 | 需求驗收通過率：功能項 | | | |
| S1 | 6 | 需求驗收通過率：畫面項 | | | |
| S1 | 7 | 美觀與易用分數（/40）／P0–P1 缺陷數 | | | |
| S2 | … | 同上 | | | |

若有 run 被安全上限中止（§5），在表下註明是哪一次，並說明該次各維度如何計入。

## 3. 需求驗收標準逐項結果
| 情境 | 項目 | A 組通過次數 | B 組通過次數 |
|---|---|---|---|
| S1 | F6 改數量後總額更新 | 3/3 | 1/3 |
只列兩組結果不同的項目；全部相同的項目只寫數量。「無法測」另計。

## 4. 美觀與易用：impeccable 發現的主要缺陷
每組列出出現 2 次以上的缺陷（只出現 1 次的算個案，不當結論）。

## 5. 代表性例子
每個判讀為「A 較好」或「B 較好」的維度，各附 1 個例子：A/B 截圖並排，或 transcript 摘錄。

## 6. 評審可信度
- negative control：分數多少，是否明顯低於正式產出
- 重測一致性：同一份產出兩次評分差多少
- 人工抽查：抽了哪 2 份，與評審 agent 是否一致

## 7. 限制與下一步
- 樣本數（每格 n=3）不足以宣稱統計顯著
- 本階段沒涵蓋的條件（MVC、ZK 10）
```

## 8. 執行記錄

每次執行的結果與執行中做的修正都在 [`zul-writer-ab-runlog.md`](zul-writer-ab-runlog.md)：S1 pilot、pilot 對計畫的修正、功能項分不出差別的分析、第一階段的準備、ZK 11 pilot（S4）。

## 9. 成本估計（第一階段，估計值）

寫作：A 約 0.5、B 約 0.3 USD/次（S2 未知，先以 S1 計）→ 12 runs 約 5 USD。
評審：每次 run 一次畫面項（約 0.1）＋一次 impeccable（約 0.25）→ 約 4 USD；加上重測與 negative control 約 1 USD。合計約 10 USD。
