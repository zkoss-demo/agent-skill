# SKILL.md 條件段落外移（489 → 目標約 400 行）

## Context
`skills/zul-writer/SKILL.md` 每次觸發都整份載入。上一輪精簡（`tasks/skill-md-slimming.md`）已從 753 行降到 489 行，
但仍有不少段落只在特定條件下才用得到（有 mockup、ZK 11+、preview 被跳過、出現 `LAYOUT:` finding…）。
這次把「條件成立才需要」的細節移到對應 reference，SKILL.md 只留**一行觸發條件 + 連結**；
每天都會用到的規則（步驟路由、`CONTROLLERS:` 判讀、What to fix、輪數上限、`--run-controllers` 安全規則）留在主檔。

## 原則
- 移走的內容一字不漏落地到目的檔（目的檔已有就不重複貼，只刪主檔）。
- 主檔留下的那一行要寫清楚「什麼情況下去讀哪一節」，否則等於刪掉。
- 不改任何操作規則的意思，只換位置。

## 要移的段落

| # | SKILL.md 段落（現行號） | 條件 | 去處 | 主檔留下 |
|---|---|---|---|---|
| 1 | Visual Analysis（72–82） | 使用者給圖片/mockup | `references/ui-to-component-mapping.md` 開頭新增 *From a mockup* 節 | Workflow Overview 的 Alternative entry 一行改指向該節 |
| 2 | Step 1 Q1 的 ZK 11+ 抓 utility class 指令（104–109） | ZK 11+ | 已在 `marble-utility-classes.md` *Fetching the list*，直接刪指令 | 「ZK 11+：先讀 marble-utility-classes.md 抓 class 清單」一句 |
| 3 | Step 1 Q7 theme/density 細節（133–137） | 資料密集頁且非 compact | `references/styling.md` 新增 *Theme and density* 節 | Q7 一句 + 連結 |
| 4 | Step 2 Model-driven 四條 bullet（190–198） | 問題 4 答 model-driven / 有 chart | 已在 `model-driven-pages.md`，刪 bullet | 保留「讀這份檔」那句 + 一句「先寫死資料排版，Step 5 後再搬進 controller；chart 例外」 |
| 5 | Step 3 Usage tracking（238–240） | 只有開發 skill 本身時需 `--dev` | `references/validation-layers.md` 新增 *Usage tracking* 節 | 「開發/測試本 skill 時加 `--dev`」一句 |
| 6 | Step 5 Viewport 段（309–311） | 有 mockup / 長頁 / vflex 殼 | 已在 preview-guidelines *Choosing the viewport* | 一句 + 連結 |
| 7 | When there is no preview（317–326）的 retry/flag 細節 | exit 2 | preview-guidelines *PREVIEW_SKIPPED* 節前加 *What to do* 段 | 核心兩句：exit 2 不是 ZUL 缺陷、一行回報、不描述沒看到的圖 |
| 8 | `LAYOUT:` rule 修法表（350–358） | 出現 finding 時 | 已在 preview-guidelines *Layout findings*（同內容更詳細）；把「icon-not-rendered 要相信它，不要猜 webfont」補進那節 | 「有 LAYOUT finding → 查 Layout findings 表；先修它再修目測問題」 |
| 9 | When the image shows a defect but not its cause（384–395） | 需診斷時 | 已在 preview-guidelines *Probing*；把 `$id` 寫法確認在那節 | 一句：「看得到缺陷看不出原因 → 用 `--probe`/`--dump-dom`，不要重 render」+ 連結（路由表那行也已提） |
| 10 | Hidden states 與 largest record / rejected input（423–443） | `HIDDEN:` 有項目，或頁面有選取驅動的內容 | preview-guidelines *A page with an empty state* 後新增 *Rendering the other states* 節 | 觸發句：「`HIDDEN:` 有預期要看到的項目，或頁面有選取／輸入驗證 → 讀該節，加跑 largest record 與 rejected input 兩張」 |
| 11 | Disabled and empty（445–453） | 出現 `DISABLED:`/`EMPTY:` | preview-guidelines 新增 *Disabled and empty* 節 | 輸出區塊表那列改指向該節 |

**留在主檔不動**：Workflow、步驟路由表與其下四段、Step 1 Q2–Q6 與 unattended 指標、Step 2 guidelines、Step 3 指令＋layer 表、
Step 4 全部、Step 5 指令／圖片位置／`--run-controllers`／`CONTROLLERS:` 表／輸出區塊表／What to fix／What you cannot judge／
What no measurement covers／How many rounds。

## 其他要改的
- 版本：3.3.2 → 3.3.3，改 `SKILL.md` `metadata.version` 與 `marketplace.json`，並在 skill 的 CHANGELOG 記一行（若有）。
- 其他檔案中引用被移動段落名稱的地方（例如 reference 寫 "see SKILL.md *Hidden states*"）一併改指向新位置。
- 計畫副本寫到 `tasks/skill-md-conditional-split.md`（中文、可勾選）。

## 驗證
1. `wc -l SKILL.md` 約 400 行以下。
2. 腳本檢查 SKILL.md 及所有 reference 內的 `references/*.md`、`assets/*` 連結都存在，`*節名*` 指向的標題都存在。
3. 逐段比對：舊 SKILL.md 每個被移段落的關鍵句（指令、flag、規則）都能在新位置 grep 到。
4. `grep -rn "SKILL.md" skills test` 確認沒有指向已移走段落的文字。
5. `python3 test/run-version-consistency.py` 通過。
6. （可選，需你決定）cleanroom A/B 比對 3.3.2 vs 3.3.3，確認 Step 5 多 state render 行為沒有消失——#10 是最可能改變行為的一項。

## 提交
完成後一個 commit：`refactor(zul-writer): move conditional sections out of SKILL.md`；不 push。

## Review（2026-12-17）
- [x] 1–11 全部完成；#2、#4、#6、#8、#9 目的檔已有同內容，只刪主檔；#1、#3、#5、#7、#10、#11 新增段落到 reference。
- SKILL.md：489 → 419 行（未達 400 的原因：路由表、What to fix、輪數規則等必讀內容保留不動）。
- 驗證：連結全部存在；SKILL.md 中 12 處「*節名* in [檔案]」都對得到標題；21 個被移段落的關鍵句（指令、flag、規則）全部能在 skill 內找到；`test/run-version-consistency.py` 通過。
- 版本 3.3.2 → 3.3.3。
- [x] 驗證第 6 項 cleanroom A/B（D1 = A）：new 不比 old 差；額外狀態畫面兩組都只有 1/4 次。詳見 `tasks/zul-writer-ab-runlog.md` §7。
