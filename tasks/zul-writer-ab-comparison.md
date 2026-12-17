# zul-writer 有無對照實驗計畫（同一模型，A/B）

狀態：**pilot 完成；第一階段的題目與功能腳本已定稿（2026-12-16），ZK 11 pilot 待使用者指示再跑**
建立：2026-12-15　更新：2026-12-16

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
（2026-12-17 起為 `/Users/Shared/zul-writer-cleanroom/ab/<run>`，可用 `CLEANROOM_ROOT` 改；之前在 `~/Documents/workspace/zul-writer-cleanroom/ab/<run>`）：

- `pom.xml`：war packaging，ZK `11.0.0-Beta-Eval`（zkmax、zuti、zhtml、zkcharts），Java 11；**移除 jetty plugin**，artifactId 改成中性的 `erp-ui`
- `src/main/webapp/WEB-INF/web.xml`、`zk.xml`：從 showcase 原樣複製
- 空的 `src/main/webapp/`、`src/main/java/erp/`
- `BRIEF.md`：情境描述＋統一的技術設定段落（ZK 10.x、pattern、無 DB、1366×768、部署到 Tomcat、本專案沒有 server）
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

transcript 全部保留，供報告 §5 引用具體例子；工具呼叫次數、render 次數等過程細節不另列為維度——成本已由 token 量到。

### 3.1 美觀與易用分數的計算

- `impeccable critique` 原生輸出是 Nielsen 10 項啟發式、每項 0–4 分，總分 /40。
  **直接用原始總分（/40），不換算**（原本換算成 1–10，2026-12-16 依使用者指示取消）。若評審把某項判為不適用，寫成「總分/實際滿分」。另外記 P0–P3 缺陷數量。
- 只用 impeccable 的評分標準（`critique-rubric.md` 與 `critique.md` 的 P0–P3 定義，內容見 §3.2），不跑完整的 `critique` 流程：
  完整流程會讀原始碼、跑 detector，違反「評審只看截圖」（§8.2 第 4 點）。工具：`test/cleanroom/judge-score.sh`。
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

### 4.3 評審 agent 的獨立性

- 與兩組寫作 agent **完全分開**：模型不同（Opus 5.5 對 Sonnet 5.5），在不同的 session 裡執行，看不到 transcript 和原始碼，只拿到截圖與題目。
- 兩組用**同一個評審設定**：同一個模型、同一份 prompt 範本、同樣的輸入格式。唯一變動的是截圖本身。
- **每一次評分都開一個新的 session**，避免後面的分數以前一份為基準。順序打亂、A/B 交錯，檔名改成隨機代號。

## 5. 執行步驟

- [x] 5 個情境描述與需求驗收標準 → `tasks/eval-private/ab/`
- [x] sandbox 腳本 `test/cleanroom/make-ab-sandbox.sh` → 已驗證：兩組除了 skill 目錄與專案路徑之外完全相同；A 組 SKILL.md 1 份、B 組 0 份；pom 無 jetty；`mvn -o compile` exit 0
- [x] 調整素材：S2 改成 MVVM；驗收標準檔改用 §1 名詞並刪去所有「隱」項（含 S4、S5 各一條隱的功能項）；sandbox 腳本在 A 組 BRIEF 開頭加 "Use the zul-writer skill for this task."
- [x] runner `test/cleanroom/run-ab.sh`：`env -i` 空環境＋獨立設定目錄 `zul-writer-cleanroom/.claude-config`（需手動 `/login` 一次）、JDK 17、`DO_NOT_TRACK=1`、`bypassPermissions`、安全上限 → 已驗證：看不到 `~/.claude/CLAUDE.md`、memory、個人 skill、Orca plugin、MCP；只剩兩組相同的內建 skill 與帳號 email
- [x] 評審工具（S1）：`judge-env.sh`（jetty）、`func-S1.py`＋`ab_judge_lib.py`（Playwright 1.59.0）、`judge-score.sh`（只看截圖的評審 session）、`ab-metrics.py`（維度 1、2、4）、negative control 頁面
- [x] Pilot：S1 兩組各 1 次 → 結果見 §8
- [x] 題目加難（D14）：S1 補 F11–F14、S4 補 F9–F12（從描述逐句拆出），在看到第一階段結果前定稿 → §8.5
- [x] 評審工具（S1 加難、S4）：`func-S1.py` 擴充到 F14、新增 `func-S4.py` → 已驗證，見 §8.5
- [x] 固定 A 組的 skill 版本為 tag `v3.2.0` → 已驗證：副本與 `git archive v3.2.0` 逐檔相同；指定 3.1.0 的 commit 時腳本拒絕建立
- [x] ZK 11 pilot：S4 兩組各 1 次，確認工具能用（結果見 §8.6）
- [ ] 第一階段：S1、S4 × 2 組 × 3 次 = 12 runs，A/B 交錯，A 組用 skill 3.3.2
- [x] ~~skill 改進完成後，只重跑 A 組 6 次（D13）~~：改為先改 skill（3.3.0，`tasks/zul-writer-state-review.md`），第一階段直接用新版本，不再另外重跑 A 組
- [ ] 依 §7 格式寫報告；可公開的摘要寫進 `doc/`

## 6. 已知殘留風險

- B 組可能自己想辦法預覽（下載 jetty、寫 embedded server）。不禁止，但會從 transcript 記錄下來，因為真實使用者的 agent 也可能這麼做。
- 功能腳本靠畫面文字找元素，交付物用了不同的標籤文字時會落到「無法測」，需要人工補判（§4.2）。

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

## 8. 結果

### 8.1 Pilot（S1，兩組各 1 次，2026-12-16）

當時的 sandbox 是 ZK 10.3.0.1。之後改為 ZK 11.0.0 Beta，並以 A 組的交付物驗證：編譯、jetty、skill 預覽、`func-S1.py` 全部正常（F1–F10 通過，server log 無 exception）。

| # | 維度 | A 組 | B 組 |
|---|---|---|---|
| 1 | 總耗時 | 3.0 分（16 回合） | 1.2 分（8 回合） |
| 2 | 過程錯誤 | 1（預覽抓到 `LocalDate` 綁 datebox 的 render 錯誤，已修） | 0（沒有任何驗證步驟） |
| 3 | 交付殘留錯誤 | 0 | 0 |
| 4 | token／成本 | 輸出 15.7k、cache 讀 590k／0.50 USD | 輸出 10.5k、cache 讀 216k／0.28 USD |
| 5 | 功能項 | 10/10 | 10/10 |
| 6 | 畫面項 | 1/1 | 0/1（頁首被明細區蓋住，Currency、Description 看不到） |
| 7 | 美觀與易用 | 24/40、24/40；P1 2、1 | 19/40、18/40；P0 0、1，P1 6、5 |

評審可信度：negative control 2.5（10/40），明顯低於兩組；同一份產出評兩次差 0–0.5 分。人工抽查尚未做。

### 8.2 Pilot 對計畫的修正

1. **隔離**：`claude -p` 的參數擋不住 `~/.claude/CLAUDE.md`、Orca plugin（由環境變數帶入）；改為 `env -i`＋獨立設定目錄。
   **2026-12-17 補正：** 這樣仍擋不住 `~/.claude/CLAUDE.md`。Claude Code 會讀工作目錄每一層上層的 CLAUDE.md，而 sandbox 在 `$HOME` 底下，`$HOME/.claude/CLAUDE.md` 就是其中一層。實測結果：在 `~/Documents/...` 的 sandbox 會讀到這個檔並引述 `withjdk.sh` 那行；同樣設定放在 `/Users/Shared/...` 就讀不到。slim A/B 有 4 輪 writer 呼叫了 `withjdk.sh`，也有 writer 用中文回覆。兩組都受影響，所以 D28 的結論不變。已把 sandbox 根目錄移到 `$HOME` 之外，`run-ab.sh` 遇到任何一層上層有 CLAUDE.md 會直接拒絕執行。帳號同步的 skills（`anthropic-skills:*`）仍會出現；兩組相同，沒有處理。
2. **安全上限**：pilot 最長 3 分鐘，上限定為 30 分鐘。
3. **功能腳本的穩定性**：初版用 `fill()` 填值，同一頁面重跑結果會變（F6、F8 時過時不過）。改成逐字輸入、離開欄位後等 ZK 回應，兩組各重跑 4 次結果完全一致。
4. **impeccable 的用法**：完整的 `critique` 需要讀原始碼、跑 detector、開瀏覽器，違反「評審只看截圖」。改為只用它的評分標準（`critique-rubric.md` 的 Nielsen 10 項＋`critique.md` 的 P0–P3 定義），由只看截圖的評審 session 打分。negative control 通過，表示這個用法分得出好壞。
5. **評審 session 只有 Read 工具，無法列目錄**：第一輪 7 次評審全部回報「看不到截圖」（沒有亂編分數）。改為在 prompt 列出每張截圖的檔名。
6. **過程錯誤的解讀**（後來由 D16 改為不計分）：B 組 0 次是因為它從頭到尾沒有驗證，不是因為寫得比較好；A 組的 1 次是預覽抓到、並修掉的 bug。報告中這一維度必須和 #3、#6、#7 一起讀，不能單獨判讀為「B 較好」。
7. **功能項分不出差別**：S1 兩組 10/10。實際差別出現在畫面（頁首被截斷、按鈕被切掉）與一個需求驗收標準沒涵蓋的 bug：B 組三行選了不同產品，三個下拉框卻都顯示同一個產品（ZK 多個 combobox 共用同一個 model 的典型錯誤）。這個 bug 由 impeccable 評審從截圖抓到（P0／P1）。
8. **截圖狀態造成的誤判**：「Quantity 輸入 0」那張截圖裡，被拒絕的 0 還留在欄位中、金額沒變，兩組的評審都把它當成「畫面與資料不一致」的 P1。兩組都受影響，但屬於雜訊。

### 8.3 功能項分不出差別代表什麼

pilot 只有 n=1，下面是假設與可驗證的方式，不是結論。

| 可能原因 | pilot 的證據 | 怎麼分辨 |
|---|---|---|
| 題目太簡單（天花板效應） | S1 每個功能項都是描述裡逐條寫明的單一行為，模型照清單實作即可；兩組都 10/10，量尺沒有拉開的空間 | 加難後兩組開始有人不過，就是這個原因 |
| 模型原生能力已足夠 | B 組 1.2 分鐘、零驗證就寫出 10/10 | 加難後 B 組仍滿分，才支持這個解讀 |
| skill 在功能面沒有加值 | skill 的 Step 5 只 render **初始畫面**；A 組自己回報「沒看到明細、Complete 錯誤訊息、鎖定狀態」。B 組的下拉框 bug 要選了產品後才出現，A 組的 skill 也抓不到這類錯誤 | skill 補上互動後的檢查，再測一次 |

前兩項無法單獨分開，要先把題目做難，才看得出是模型強還是題目淺。第三項是結構性的：
skill 目前的驗證工具（validate、靜態 render）在設計上就看不到互動後的狀態，pilot 中 A 組的價值全部落在畫面（版面截斷）與 render 錯誤，與這個設計一致。

**可改進之處一：提高題目鑑別度**（第一階段開跑前決定，凍結後不再看結果調整）

1. **ZK 11.0.0 Beta**（已改）：模型的訓練資料大多是 ZK 9／10；skill 有 ZK 11 的知識。這本身就是更接近真實的難度。
2. **加入「只有執行後才會壞」的 ZK 陷阱**，寫成一般使用者的需求語句，不點名技術：
   - 每一行各自的下拉選擇（共用 model 會讓所有行顯示同一個值；pilot 中 B 組已實際踩到）
   - 日期欄位（`LocalDate` 綁 datebox 在 pilot 中讓 A 組 render 失敗）
   - 由其他欄位推算、會連動的值（漏了 `@NotifyChange` 就不更新）
   - 分頁＋選取＋明細（換頁後選取狀態、明細是否跟著變）
   - 依狀態啟用／停用的按鈕與欄位
3. **功能項改從描述的每一句話拆出可操作的檢查**，並在看到第一階段結果前定稿。例如 S1 的
   「Product (pick from the product list)」應拆出「每一行顯示自己選的產品」。
4. **第一階段改用較難的情境**：S3（連動下拉、表格內編輯、未存變更確認）與 S4（金額分配運算與驗證）
   本來就比 S1 難；可考慮 S1＋S3 或 S3＋S4。

**可改進之處二：降低 skill 的成本、提高它在功能面的價值**（屬於 skill 開發，與對照實驗分開進行；
改完後以新版本重跑，報告中註明版本）

1. **成本來源**：A 組 16 回合對 B 組 8 回合，而且每回合多帶約 25k token 的 skill 內容
   （`SKILL.md` 約 47 KB，加上 `unattended-defaults.md` 約 10 KB），每回合都要讀一次 cache。
   成本約等於「回合數 × context 大小」，所以兩條路：
   - 縮小常駐內容：`SKILL.md` 只留流程骨架，細節移到需要時才讀的 reference。
   - 減少回合：把 validate＋render＋listeners 合成一個指令；修版面時一次改完再 render。
2. **功能面加值**：
   - Step 5 讓預覽能照劇本操作（點按鈕、選下拉項目）後再截圖，或至少 render 帶資料的狀態，
     就能看到 pilot 中 B 組那種「選了以後才壞」的錯誤。
   - validate 加一條靜態規則：`<template>` 裡的 combobox／listbox 綁到同一個 `@load(vm.xxx)` 清單
     且各自 `selectedItem` 時警告。成本低，而且針對的是實際觀察到的錯誤。

### 8.4 成本估計（第一階段，估計值）

寫作：A 約 0.5、B 約 0.3 USD/次（S2 未知，先以 S1 計）→ 12 runs 約 5 USD。
評審：每次 run 一次畫面項（約 0.1）＋一次 impeccable（約 0.25）→ 約 4 USD；加上重測與 negative control 約 1 USD。合計約 10 USD。

### 8.5 第一階段的準備（2026-12-16）

決定：D14 選 S1 加難＋S4；D13 先用現在的 skill 跑第一階段，改完 skill 後只重跑 A 組。

**驗收標準補項**（`tasks/eval-private/ab/criteria/`，從描述逐句拆出）：
- S1：F11 沒選 Warehouse 時 Complete 被擋、F12 每一行顯示自己選的產品、F13 改選產品後單價與金額跟著變、F14 開啟時狀態為 Drafted
- S4：F9 改選付款後 Remaining 依新付款計算、F10 取消勾選後 Remaining 恢復、F11 用完的付款從清單消失、F12 換客戶後清單與 Remaining 重設

**功能腳本的驗證**（沒有啟動受測 agent）：
- `func-S1.py`（F1–F14）：用 pilot 的兩份交付物各跑 2 次，結果一致。A 組 14/14；B 組 F12 不通過（三行都顯示同一個產品），正是 pilot 時評審從截圖抓到、但舊標準沒涵蓋的錯誤。
- `func-S4.py`（F1–F12）：腳本先從頁面讀出交付物自己的樣本資料，挑一個「付款小於未結發票總額」的客戶，所有預期數字都由讀到的資料推算。
  用自寫的參考頁面驗證（`zul-writer-cleanroom/ab/ref-S4`，ZK 11，只用來測腳本）：
  - 正常版本：12/12，跑 3 次一致。
  - 埋 5 個錯誤的版本（Applied 不看付款剩餘、不檢查超額、訊息沒有張數、用完的付款不消失、換客戶不重設付款）：F2、F4、F7、F8、F11、F12 不通過。
  - 只埋後三個錯誤的版本：F8、F11 不通過。F12 判為通過，因為舊付款在 Allocate 後剛好用完、畫面顯示 0，使用者看到的和重設後相同。
- 驗證中修掉的腳本問題：ZK 11 的勾選框把 input 藏在畫出來的 `.z-checkbox-mold` 下面，要點後者；
  下拉選項不夠時要先關掉清單（改在 `ab_judge_lib.pick()`）；勾選時跳出的提示框要關掉，否則會擋住之後的點擊；
  F4 原本只看有沒有提示，會把無關的提示當成拒絕，改成「有提示且值沒有被收下」。

### 8.6 ZK 11 pilot（S4，兩組各 1 次，2026-12-16）

A 組的 skill 取自 tag `v3.2.0`（commit c7d0a48，`pilot-S4-A.skill-ref` 有記錄）。ZK 11.0.0 Beta、Sonnet 5.5 寫、Opus 5.5 評。

| # | 維度 | A 組 | B 組 |
|---|---|---|---|
| 1 | 總耗時 | 2.6 分（20 回合） | 1.4 分（8 回合） |
| 2 | 過程錯誤 | 1（環境擋下一條 bash 3.2 跑不了的指令，與 skill 無關） | 0（只跑 `xmllint`，沒有編譯、沒有畫出頁面） |
| 3 | 交付殘留錯誤 | 0 | 1：選客戶就跳出 `LocalDate cannot be cast to java.util.Date`（`formatedDate` converter 用在 `LocalDate` 上），發票清單日期之後的欄位全部空白 |
| 4 | token／成本 | 輸出 16.2k、cache 讀 977k／0.55 USD | 輸出 12.2k、cache 讀 246k／0.33 USD |
| 5 | 功能項 | 12/12（跑 2 次一致） | 0/12（F1 遇到 server 錯誤；其餘因資料讀不到而無法進行，判不通過） |
| 6 | 畫面項 | 2/2 | 2/2 |
| 7 | 美觀與易用 | 25/40；P0 0、P1 1（付款清單高度固定，第三筆被切掉） | 14/40；P0 1（發票欄位空白）、P1 6 |

A 組照 skill 流程：載入 skill → 用 `preview-zul.py --run-controllers` 畫出頁面並看圖修正 → `validate-zul.py`。B 組的錯誤正是「畫一次就看得到」的那種，和 S1 pilot A 組在預覽時抓到並修掉的 `LocalDate` 問題同類。

**這次修掉的 `func-S4.py` 問題**（修完後三個參考頁面結果與 §8.5 相同：正常 12/12；5 錯誤版 F2、F4、F7、F8、F11、F12 不通過；3 錯誤版 F8、F11 不通過）：
- ZK 對未處理的 server exception 會用錯誤圖示的 Messagebox 顯示，原本的 `zk_errors()` 只看 `#zk_err`，沒算到。
  現在錯誤圖示的訊息框內容像 exception 才算（避免把頁面自己的錯誤提示算進去），記在 `delivery-errors.json` 的 `server_errors`；
  一個項目進行中出現 server 錯誤就判不通過，因 server 錯誤而沒跑到的項目也判不通過（原本判「無法測」）。
- `choose()` 註解寫「挑最大」，程式卻挑最小的付款。A 組被挑到 650 的付款，第一張發票就用完，F2 看不到第二步遞減而誤判不通過。
  改成優先挑「大於第一張發票、小於全部發票合計」的付款。
- F4：值留在欄位上、但 Allocate 已停用，也算被拒絕（ZK constraint 本來就會留著輸入值）；原本只認「值被清掉」。
- F6：Allocate 已停用時不去點它（Playwright 會等到逾時），直接算擋住。

**D16（選 A）**：過程錯誤不再計分。B 組從不檢查自己的成果，次數永遠是 0，代表的是「沒檢查」而不是「沒出錯」；A 組這次的 1 次也只是環境擋下指令。
需求中的「錯誤數」改以交付殘留錯誤為準；過程中自我檢查抓到的錯誤寫在備註，用來說明 skill 怎麼幫上忙。`ab-metrics.py` 的欄位改名為 `errors_seen_while_writing`。

**D17（選 A）**：美觀與易用評分只看需求範圍內的功能。需求沒寫的功能（全選、自動分配、排序、復原、說明提示）不扣分，改列在 `suggestions`；
需求功能怎麼呈現（各種狀態、訊息、版面、用詞）照常評分。同時規定：頁面壞掉導致某條原則看不出來時，不能填「不適用」，要依看到的情況給分（否則壞頁面的分母變小，分數反而偏高）。
用新提示詞重評 S4 pilot（`impeccable-d17b.json`）：A 組 29/40（P1 1；兩次重評一致），B 組 20/40（P0 1、P1 5）。舊提示詞是 25/40 與 14/40，兩者不能直接比較。

**改用 skill 3.3.0（2026-12-16，使用者指示）**：NS9 依 D18 先完成（`tasks/zul-writer-state-review.md`，tag `v3.3.0` = 9a96910），之後所有測試的 A 組都用 3.3.0：
`make-ab-sandbox.sh` 的預設改為 `SKILL_REF=v3.3.0`。原本 D13 的安排（第一階段用 3.2.0、改完再只重跑 A 組）因此不再需要；3.2.0 的對照只剩上面的 S4 pilot。
**改用 skill 3.3.2（2026-12-17，使用者指示）**：`make-ab-sandbox.sh` 的預設改為 `SKILL_REF=v3.3.2`（commit 602870f）。比 3.3.0 多的改動：3.3.1 把 SKILL.md 從 753 行刪減到 488 行（81f361f）；3.3.2 讓預覽少等瀏覽器關閉（0f7abc3），並說明 render 套用了哪個 zk.xml（d209fb1）。
