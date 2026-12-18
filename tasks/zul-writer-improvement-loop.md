# zul-writer＋Preview Launcher 改善迴圈計畫

狀態：**大架構已定稿（D23–D30 已決，2026-12-17），下一步：階段 0**
建立：2026-12-17
前身：[`zul-writer-ab-comparison.md`](zul-writer-ab-comparison.md)（A/B 對照）。本計畫沿用它的評審標準與工具，但目的不同：

| | A/B 對照計畫 | 本計畫 |
|---|---|---|
| 要回答 | 有沒有 skill 差多少 | skill 和 launcher 還能改進什麼 |
| 組別 | A、B 兩組 | 只有「用 skill」一組，不跑 baseline |
| skill 版本 | 固定 | 每一輪都可能升版 |
| 情境數 | 5（第一階段用 2） | 20–30 |

## 1. 大架構：四個角色

```
Planner（本 session，Opus）
  ├─ 排程：決定這一輪跑哪兩個案例
  ├─ 讀評審報告 → 歸納成「通用的」改進項
  ├─ skill 的改進：自己做或交給 software-engineer subagent
  ├─ launcher 的改進：用 SendMessage 交給 zkidea-c5，對方在本地 build jar，不發布
  └─ 決定版號、記錄分數帳本、判斷案例是否停止

Generator（cleanroom 裡的 Sonnet 5.5，每個案例一個全新 session）
  └─ run-ab.sh 的 A 組模式：sandbox 只有 BRIEF（文字或圖片）＋ skill 副本 ＋ 本地 launcher jar

Evaluator（與 Generator 完全分開）
  ├─ 評審環境：jetty（judge-env.sh）
  ├─ 功能項：Playwright 腳本（每個案例一支）
  └─ 畫面項＋美觀與易用分數：Opus 5.5，只看截圖（judge-score.sh），每次評分一個新 session

Launcher 工程（zkidea-c5 session）
  └─ 收 Planner 的改進需求 → 修改 → 本地 build jar → 回報 jar 路徑與 sha256
```

隔離規則沿用 A/B 計畫：
- 審核標準、功能腳本、評審報告都放在 `tasks/eval-private/`（已被 gitignore），Generator 的 sandbox 在 repo 外，看不到。
- Evaluator 不看程式碼、不看 transcript，只看截圖與題目。
- skill 副本一律從 git commit 取出（`make-ab-sandbox.sh` 的機制），不從工作目錄複製。
- 本地 launcher jar 經 `ZUL_WRITER_LAUNCHER_JAR` 傳進 sandbox，`run-ab.sh` 已會記下 jar 的 sha256（`26c6532`）。

## 2. 流程圖

### 2.1 整體

```mermaid
flowchart TD
    P0[階段 0：建立案例庫<br/>20–30 案例＋審核標準＋功能腳本] --> P1[階段 1：基準輪<br/>所有案例用目前版本各跑 1 次]
    P1 --> L{還有未停止的案例?}
    L -- 是 --> R[改善輪：挑 2 個案例] --> L
    L -- 否 --> F[階段 3：收尾<br/>全部案例用最終版本重跑一次<br/>＋保留組驗證]
    F --> REP[報告]
```

### 2.2 一個改善輪

```mermaid
flowchart TD
    A[Planner 依排程挑 2 個案例] --> B[從 git 固定 commit 建 sandbox<br/>skill vX.Y.Z ＋ launcher jar sha256]
    B --> C1[Generator 案例 1]
    B --> C2[Generator 案例 2]
    C1 --> E1[Evaluator：jetty → 功能腳本 → 截圖 → 評分]
    C2 --> E2[Evaluator：同上]
    E1 --> G[Planner 寫進分數帳本<br/>判斷每個案例是否該停止]
    E2 --> G
    G --> H[Planner 歸納問題<br/>分成 skill 問題／launcher 問題／評審或腳本問題]
    H --> I1[skill 改進＋測試<br/>commit＋升版]
    H --> I2[launcher 需求 → zkidea-c5<br/>本地 build jar]
    H --> I3[評審或腳本問題：修工具<br/>不算 skill 的分數]
    I1 --> J[下一輪]
    I2 --> J
    I3 --> J
```

## 3. 階段 0：案例庫

### 3.1 數量與來源

- 文字描述 10–15 個、圖片 10–15 個。圖片案例附一段很短的文字（資料從哪來、MVC 或 MVVM），需求主體在圖片裡。
- 來源：ERP 情境（iDempiere 的視窗與流程）、ZK 客戶案例（https://www.zkoss.org/whyzk/CaseStudies，抓產業與畫面類型，不複製客戶的品牌或真實資料）。
- 既有的 S2、S3、S5 可以直接收進來；S1、S4 已經被拿來調整過 skill，只放進最後的回歸測試，不再當改善用的案例。

### 3.2 多樣性：用涵蓋表檢查

案例定稿前先填一張涵蓋表，每一欄至少要有 2 個案例，同一種「主要互動」不超過 3 個：

| 主要互動 | 例子 |
|---|---|
| 表單輸入與驗證 | 最多 3 個 |
| 搜尋＋清單 | 最多 3 個 |
| 儀表板（圖表、KPI） | 生產、銷售 |
| 階層資料 | 樹狀 BOM、組織圖、科目表 |
| 拖拉與看板 | 工單看板、排程 |
| 精靈（多步驟） | 開戶、報價流程 |
| 日曆與時程 | 排班、設備預約 |
| 表格內編輯 | 盤點、價格表 |
| 主從與分頁籤 | 客戶 360 視圖 |
| 版面重的唯讀頁 | 單據列印預覽、物件詳情 |

另外兩個維度也要分散：pattern（MVVM／MVC 大約 2:1）、版面容器（borderlayout、tabbox、cardlayout、portallayout、drawer 等）。

### 3.3 每個案例的檔案

```
tasks/eval-private/loop/cases/<Cnn-name>/
  brief.md          給 Generator（文字案例：需求描述；圖片案例：短說明）
  input.png         只有圖片案例
  criteria.md       審核標準，只給 Evaluator：F（功能）與 V（畫面）
  func.py           功能腳本：用畫面上的文字與角色找元素，預期值從頁面推算
```

圖片來源（D24）：自己做 mockup，部分參考網路上企業系統的畫面。

圖片案例的審核標準（D24）**不要求風格與圖片相同**（顏色、字型、間距、圖示樣式都不算），只看三件事：
- 功能：圖上看得出的操作（按鈕、可編輯欄位、分頁籤切換等）有作用
- 格局：區塊的相對位置與分區和圖片一致
- 元件：用了對應種類的元件（表格、樹、圖表、分頁籤…），欄位與欄名文字和圖片一致

## 4. 評審標準（沿用 A/B 計畫 §3）

每個案例每次執行得到：

| 指標 | 來源 |
|---|---|
| 交付殘留錯誤 | jetty log、console、ZK 錯誤視窗 |
| 功能項通過率 | Playwright 功能腳本 |
| 畫面項通過率 | 評審 agent 看截圖 |
| 美觀與易用分數（/40）、P0–P3 缺陷 | impeccable 評分標準（只看截圖） |
| 成本、時間 | 執行結果的 usage 與 duration |

**「分數提高」怎麼判定（D25）**：只和**同一個案例的上一次執行**比，不同案例之間不互相比。功能與美觀分開比：

| 面向 | 比什麼 | 提高的意思 |
|---|---|---|
| 功能 | 交付殘留錯誤、功能項＋畫面項通過數 | 殘留錯誤變少，或錯誤數相同時通過數變多 |
| 美觀 | 美觀與易用分數（/40） | 比上一次高 **2 分以上**（D30；門檻是估的，基準輪做重評後校正） |

成本與時間不進停止條件，只記錄，避免改進把成本推高卻沒人發現。

## 5. 改善輪的規則

### 5.1 排程

- 每輪 2 個案例，盡量一個文字、一個圖片。
- 挑選順序：還沒停止的案例裡，最久沒跑的優先。
- 同一輪兩個案例同時開跑（沿用 D19 的 cache 條件）。

### 5.2 案例何時停止

**兩個面向各自停（D29）**：功能與美觀各自計算「連續沒提高」的次數（和上一次比）。
- 某個面向連續兩次沒提高，那個面向停止：之後這個案例的結果不再拿來改那個面向。
- 已停止的面向仍照常評分、記錄；分數比停止時差，就列為退步，在下一輪的改進歸納中處理（不重新啟動該面向）。
- 兩個面向都停止，案例停止，不再排進改善輪。
- **執行次數上限 6 次（D30）**：到了就強制停止，並在帳本標註「上限停止」。

因此一個面向至少要跑 3 次才可能停止。練習用的案例 20 個、每輪 2 個：全部停止最少 30 輪，碰到上限最多 60 輪（估計值）。

### 5.3 改進項的歸納

Planner 讀兩份評審報告後，把每個問題歸到一類：

| 類別 | 去向 |
|---|---|
| skill 的指引不足或錯誤 | 改 `skills/zul-writer/`，附測試 |
| preview／validate 沒抓到 | 能在 launcher 做的交給 zkidea-c5；能在 skill 腳本做的自己做 |
| 評審或功能腳本的錯 | 修工具，該次分數作廢重評，不算 skill 的問題 |
| 模型個案失誤，沒有通用的改法 | 只記錄，不改 |

**改進以通用方向為主，不為了讓某個案例分數提高而改**（使用者指示，2026-12-17）：
- 每個改進項先回答：「換成另一個 ERP 頁面，這個問題還會發生嗎？」答不出會發生的頁面類型，就歸到「模型個案失誤」，只記錄不改。
- 改進寫成通用規則（例如「金額欄靠右」），不寫成案例的解法（例如「付款分配表的已分配欄靠右」）；不能出現案例專屬的名詞（欄位名、業務名詞）。
- 每次 commit 前用案例的關鍵字清單掃一次 skill 與 launcher 需求的 diff。
- 改進記錄要寫出它適用的頁面類型，以及觸發它的是哪幾個案例；只由一個案例觸發的改進，在 commit message 註明，供後續檢視。
- 保留組（§6）是最後的檢查：練習案例進步、保留組沒進步，就表示改進貼合了案例。

### 5.4 版號

- 第三個數字（patch）：修正規則、補說明、修 validate 的誤報漏報。
- 第二個數字（minor）：新增 workflow 步驟、新的檢查類別、新的腳本參數或輸出區塊。
- skill 的版號照 `CLAUDE.md`：`SKILL.md` 與 `marketplace.json` 一起改，跑 `test/run-version-consistency.py`。
- launcher 的版號由 zkidea-c5 依同樣規則決定；本地 jar 不發布，每輪記下 jar 的 sha256。
- 2026-12-18 起（使用者在 zkidea-c5 那邊預先核可）：不破壞相容的 launcher 擴充，由 zkidea-c5 直接實作，並先把需求改寫成通用的能力。只有破壞性變更才回來等核可：會改變 isolation-on（IDE）的輸出，或移除、改名 flag／header／報告欄位，或改變預設值。提需求時只寫觀察到的問題和佐證案例，不指定做法。
- launcher 擴充的收錄標準（使用者訂）：要提供讀 .zul／.java 原始碼得不到的資訊，例如解析後的 binding、controller／listener 的連接、建立後的元件樹、實際套用的佈景與設定、執行期錯誤、事件實際改了什麼；或是協助執行與截圖。輸出要結構化，讓 skill 能直接使用。提需求時要寫清楚：AI 從原始碼無法做的是哪個決定，以及哪個執行期事實能解決它。
- 每次升版打本地 tag，Generator 的 sandbox 從 tag 建立；不 push。

**實際設定（2026-12-17）**：
- skill 的 tag 一律加前綴 `loop/`（例如 `loop/v3.4.0`），不和正式發布的 `v*` tag 混在一起；基準輪用 `loop/v3.4.0`（`a8fd112`）。
- 基準輪的 launcher：3.4.0 量測時用的本地 jar `zkidea/tasks/launcher-builds/zk-preview-launcher-2.0.0+159-61cf2ae.jar`（3.4.0 的 BINDINGS 區塊需要它）。
- zkidea-c5 的約定（2026-12-17 回覆）：jar 放在 `/Users/hawk/Documents/workspace/PLUGIN/zkidea/tasks/launcher-jars/zk-preview-launcher-<version>.jar`，不會被覆蓋；版號（2.0.1、2.1.0…）只是 feature branch 上的本地版號，正式版號由使用者合併時決定；連續的需求疊在同一個 branch，新 jar 含先前的修正；需要使用者決定的需求，對方會回報「卡住」而不自行猜測。

### 5.5 和 zkidea-c5 的分工

- Planner 寄出的需求包含：問題現象（截圖或 log 摘錄）、期望行為、怎麼驗證。不寄審核標準與案例的 brief。
- launcher 有待改的項目時，下一輪**等**新 jar 到了才開跑（D26）：每一輪的 skill 與 launcher 是配套的。等待時 Planner 可以先做 skill 的改進。

## 6. 階段 3：收尾與防止退步

- 保留組（D27）：另做 4 個案例（2 文字＋2 圖片），改善期間完全不跑、Planner 也不看它們的評審報告細節，只在階段 1 和階段 3 各跑一次，量測改進是否能推廣到沒看過的案例。案例庫因此是 24 個以上。
- 回歸：所有案例（含 S1、S4 與已停止的案例）用最終版本各跑一次，和各自的最佳分數比，掉分的列出來。

## 7. 粗估成本（估計值，未實測）

- 每個案例一次：寫作約 0.5 USD＋評審約 0.35 USD（沿用 A/B 計畫 §9 的估計）。
- 階段 1（24 個案例）約 20 USD；改善輪 30–60 輪 × 2 案例約 50–100 USD；階段 3（約 26 個）約 22 USD。
- 合計約 95–145 USD，不含 Planner 與 zkidea-c5 本身的 session 成本。

## 8. 待決策事項

| 議題 | 決定（2026-12-17） |
|---|---|
| D23 功能項怎麼測 | A：每個案例一支 Playwright 腳本 |
| D24 圖片來源 | A：自己做 mockup，部分參考網路上的企業系統畫面；圖片案例不要求風格相同，只看功能、格局、元件 |
| D25 分數提高 | 只和同一案例的上一次比；功能與美觀分開比 |
| D26 launcher 未完成時 | B：等新 jar |
| D27 保留組 | A：另做 4 個（2 文字＋2 圖片），只在階段 1、3 執行 |
| D28 branch | A：從 `zk11-support` 開 `improvement-loop` |
| D29 停止方式 | B：功能與美觀各自停，兩者都停才停止案例 |
| D30 評分雜訊 | A：美觀至少高 2 分才算提高（基準輪重評後校正）；每案例最多 6 次 |
| D30 校正結果（2026-12-17） | 4 份交付物各再評 2 次：T04 29/29/31、I05 32/31/31、T10 25/28/25、I11 34/33/33，單次評分的差距最大 3 分，超過門檻 2。改為每次執行由 2 個獨立評審評美觀分數、取平均，門檻維持 2。negative control 15/40，明顯低於所有正式產出（最低 25） |
| D31 launcher 點擊觸發 server 事件（2026-12-18） | A：使用者在 zkidea-c5 核可。launcher 2.1.0 只在 `--isolation off`、而且 controller 確實執行時保留 desktop，讓 `/zkau` 事件真的執行；第 6 輪等這個 jar（D26） |

## 9. 進度

- [x] 計畫定稿（D23–D30），branch `improvement-loop`（`a2ff6ba`）
- [x] 階段 0：24 個案例（`tasks/eval-private/loop/cases/CATALOG.md`），每個有 brief、criteria、func.py，圖片案例另有 mockup.png。功能腳本都採寬鬆的標籤比對（同義詞、忽略大小寫與多餘字詞），起因是 e2e 測試中 `func-S4.py` 因欄名 "Payment Document No" 判 12 項全部無法測
- [x] runner `test/cleanroom/loop.py`（`ca22f1f`、`3f495ce`）：run／pair／rejudge／status／next，32 個單元測試通過；S4 e2e 一次 0.76 USD
- [x] 與 zkidea-c5 約定需求格式與 jar 交付（§5.4）
- [x] 階段 1：基準輪，24 個案例 × `loop/v3.4.0` ＋ launcher `2.0.0+159-61cf2ae`（2026-12-17 開跑，每批 4 個）
- [x] 基準輪後：修功能腳本在真實 ZK 頁面上的錯誤並 rejudge；重評 2 份校正美觀分數雜訊（D30 門檻）；negative control
- [x] 改善輪
- [x] 階段 3：收尾與回歸（含修 `func-S4.py` 的欄名比對）

## 10. 審查（2026-12-18）

細節與每個案例的分數見 `tasks/zul-writer-improvement-loop-log.md` 的階段 3 三節。

- **結果**：skill 3.4.0 → 3.17.5、launcher 2.0.0 → 2.1.0。練習組 20 個案例全部依 D29／D30 停止；最終重跑和階段 1 同一案例比，美觀平均 30.21 → 31.23，P1 9 → 4、P2 56 → 36。功能 208/215 → 204/215，差距來自 T10、I05 兩個頁面的真實缺陷
- **保留組**（沒看過的案例）：美觀 30.63 → 31.38，在雜訊範圍內；P1 1 → 0、P2 10 → 6。能說的是嚴重問題變少、沒有退步，不能說美觀分數提高
- **回歸組**：S1 找到共用 `ListModelList` 的缺陷（3.17.4 修），S4 持平
- **限制**：每個案例每個版本多半只跑一次，美觀分數同條件下差 1–2 分是常態；評審腳本在過程中多次放寬（標籤比對、等動畫、點 checkbox 的位置），較晚的功能分數比較寬鬆。3.17.4、3.17.5 的兩條新規則只用 render 驗證，沒有再跑案例
- **後續建議**：preview 加「可點元素中心被蓋住」的量測（I05）；SKILL.md 瘦身（已寫明的陷阱仍被忽略，T10）；清理 `/Users/Shared/zul-writer-cleanroom/{ab,loop}/` 下的 `rc-*` 複本與 scratchpad 內的 judge 複本
