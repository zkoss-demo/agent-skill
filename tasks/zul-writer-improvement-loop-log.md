# zul-writer 改善迴圈：執行記錄

計畫：[`zul-writer-improvement-loop.md`](zul-writer-improvement-loop.md)。逐次分數在 `tasks/eval-private/loop/ledger.json`（examiner-only），
`python3 test/cleanroom/loop.py status` 印出目前狀態。

## 基準輪（2026-12-17～18）：skill `loop/v3.4.0`＋launcher `2.0.0+159-61cf2ae`

24 個案例各 1 次，每批 4 個同時跑，寫作約 24 分鐘；含功能腳本修正後的重評，總成本 22.98 USD（measured，ledger 加總）。

| 指標 | 結果 |
|---|---|
| 交付殘留錯誤 | 24/24 為 0 |
| 功能項 | 22 個案例全過；T10 9/13、I09 8/11 |
| 畫面項 | 只有 I11 一項不通過 |
| 美觀與易用（2 位評審平均，/40） | 26.0（I09）～38.1（I03） |

功能腳本在真實 ZK 頁面上的錯誤（寫在交付物出現之前）：13 個案例有腳本錯，全部修好後重評。常見原因：listbox 的表頭 `<table>` 被當成表格根節點、空表格的提示列被當資料列、ZK checkbox 的文字在旁邊的 Label、讀到 ZK 隱藏的 input、拖拉時抓到訊息文字。

評分工具修正：
- 單次評分雜訊最大 3 分（4 份交付物各評 3 次），改為每次執行 2 位評審取平均（`fd51907`，D30 校正）。
- 評審把某項標為不適用時滿分會變小（例：26/28），平均前要先換算到 /40（`06130dc`）。I03 從 32.5 更正為 38.1；其餘案例不變。

### 交付物的真實缺陷（2 個，都是 MVVM 寫法）

- T10：表格內編輯一律被拒。`onChange="@command('x', v=event.value)"` 再於 Java 檢查 `instanceof Number`，實測收到的值是文字。
- I09：改數量後該列小計不更新。畫面用 `@load(vm.lineTotal(line))`，程式通知的是 `line` 的 `lineTotal`。

### 問題歸納（只看 20 個練習案例）

詳細：`tasks/eval-private/loop/round0-findings.md`（評審意見）、`round0-process.md`（寫作過程）。

評審意見中 ≥6 案的主題：字太淡（10）、按鈕沒有主次（9）、欄寬失衡（9）、訊息蓋住資料（7）、1366×768 首屏放不下主要動作（7）、hover／選取樣式混淆（7）、大片空白（7）、固定高度捲動區切掉列（6）、驗證錯誤沒標在欄位（6）、成功沒有回饋（6）、能點的不像能點（6）。最低的啟發式：錯誤辨識與復原 2.79、事先防錯 2.90、系統狀態看得見 2.95。

寫作過程：
- 8/20 交付的最終狀態沒有被看過（最後一次修改後沒有再 render，或 render 了沒讀圖）
- `NEXT:` 指的其他狀態只有 1/11 照做；兩個 P1 出在沒 render 的狀態
- 65/66 次 render 的輸出被 `tail`／`grep` 過濾，4 次把空的 grep 當成「沒有問題」
- 18/20 遇到 macOS `sed -i` 失敗，其中 14 次接著 render 了沒改到的檔案
- `HIDDEN:` 只印出 tag、無法拿來 `--click`；捲動區內看不到的列被報成 `clipped-text`；`NEXT:` 雜訊多；明確指定 jar 時每次都印出多行的 pin 警告
- `BINDINGS:` 漏掉 `@command('x', self.value)` 這種沒有 key 的參數（2/20），binder 載入時才失敗

## 第 1 輪改進 → skill 3.5.0（`e375b4b`）＋launcher 2.0.1

- skill（文件）：結束在最終標記的 render；逐一 render 需求描述的狀態；不過濾報告；不用 `sed -i`；設計品質檢查項；三個 MVVM 寫法規則
- skill（腳本）：`HIDDEN:` 給可用的定位字串；捲動區內的列不報 `clipped-text`；精簡 `NEXT:`；明確指定的 jar 只印一行；validate 擋下沒有 key 的 `@command` 參數
- launcher 需求 #1（zkidea-c5，2026-12-18）：`BINDINGS:` 要抓到 binder 會拒絕的註解參數語法
- skill（腳本，額外）：指定的 jar 可用 `ZUL_WRITER_LAUNCHER_VERSION` 宣告版本（`bc28f43`）。基準輪的寫作者因 jar 版本無法辨識而沒有 `--listeners`、classpath file、zk.xml 狀態，和使用正式版的使用者條件不同；第 1 輪起才補上
- 更正：launcher 需求 #1 原本把「參數沒有 key」當成載入失敗的原因。zkidea-c5 實測：沒有 key 的參數會讓指令名稱被悄悄丟掉（不會失敗），載入失敗的是 key 叫 `value` 時和指令名稱相撞。launcher 2.0.1 回報後者；前者由 skill 的 validate 擋

## 第 1 輪（2026-12-18）：T01、I01 × skill 3.5.0＋launcher 2.0.1

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T01 | 0, 11 → 0, 11 | 30.0 → 30.0 | 都沒提高 |
| I01 | 0, 13 → 0, 13 | 29.0 → 30.1 | 都沒提高（美觀差距 < 2） |

兩位寫作者都以讀過最終 render 收尾，沒有過濾報告。未改善的原因：
- T01：Reset 和 Search 同為實心主要按鈕。3.5.0 加了「按鈕要有主次」，但沒告訴寫作者 ZK 怎麼做次要按鈕；skill 規定 Marble class 只能取自 manifest，而按鈕變體不在 manifest 裡
- I01：兩個 P1 都是範例資料自相矛盾（趨勢圖加總和 KPI 不符）。基準輪也在 3 個案例出現

### 第 2 輪改進 → skill 3.5.1

- styling.md 新增 *Button variants (ZK 11)*：實測 ZK 11.0.0-Beta 的 `z-button-outlined`／`-text`／`-secondary`／`-outlined-error` 等（render 確認、validate 通過；ZK 10.x 的 jar 都沒有這些 class）
- SKILL.md：按鈕主次指向上述做法；新增「範例資料要自洽」

## 第 2 輪（2026-12-18）：T02、I02 × skill 3.5.1＋launcher 2.0.1

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T02 | 0, 11 → 0, 11 | 30.5 → 30.0 | 都沒提高 |
| I02 | 0, 16 → 0, 16 | 30.5 → 31.6 | 都沒提高（美觀差距 < 2） |

兩份交付物都沒用到 3.5.1 的按鈕變體。未改善的原因：
- T02：破壞性選項（捨棄已輸入的盤點）和安全選項都是實心主要按鈕，兩位評審一位判 P1。這組按鈕是 `Messagebox` 畫的，不是頁面上的 `<button>`，按鈕主次的規則套不上去
- I02：深黃色徽章上的白字對比不足（兩位評審都提），屬於基準輪 10 案的「對比不足」主題；寫作者看 PNG 抓不到

### 第 3 輪改進 → skill 3.6.0

- SKILL.md：有破壞性選項的確認不要用 `Messagebox`，用自己的 modal `<window>` 搭配按鈕變體
- 預覽新增量測規則 `low-contrast`（WCAG 對比，`e859171`）：showcase 4 頁各報 0–4 行，都來自頁面自己的樣式，ZK 預設佈景沒有洗版

## 第 3 輪（2026-12-18）：T03、I03 × skill 3.6.0＋launcher 2.0.1

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T03 | 0, 10 → 0, 10 | 29.5 → 30.5 | 都沒提高 |
| I03 | 0, 12 → 0, 12 | 38.1 → 31.0 | 都沒提高（美觀下降） |

- T03 首次評審功能只有 4/8，查出是 `func.py` 的毛病：`doc` 欄位的同義詞「document」比中了「Document type」欄。改成 `["document number", "doc number", "document"]` 後新舊兩份交付物都是 8/8，重評結果如上
- T03 未改善：底部固定的動作列蓋住簽核歷程（一位評審判 P1）。預覽量不到「被固定元素蓋住的內容」
- I03 下降：1366×768 第一屏切掉時間軸最後一列，評審扣在第一屏可見度
- 兩份逐字稿裡寫作者仍然用 `| head -60`、`| sed -n '/LAYOUT/,/HIDDEN/p'`、`| grep -v` 過濾預覽報告，3.5.0 的「讀完整份報告」規則沒有被遵守

### 第 4 輪改進 → skill 3.7.0

- 預覽報告在 `STATUS:` 下一行加 `SUMMARY:`，列出各區塊的數量；完整報告另存為 PNG 旁的 `<png 檔名>.report.txt`（`02585f1`）。即使寫作者過濾輸出，也能從前幾行知道哪些區塊有內容
- SKILL.md：說明 SUMMARY 行和報告檔

## 第 4 輪（2026-12-18）：T04、I04 × skill 3.7.0＋launcher 2.0.1

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T04 | 0, 17 → 0, 17 | 30.5 → 29.5 | 都沒提高 |
| I04 | 0, 14 → 0, 14 | 31.5 → 31.5 | 都沒提高 |

- T04 寫作者仍用 `| head -60`，但 SUMMARY 行在第 2 行，過濾後仍看得到（`DISABLED 1 · EMPTY 2 · NEXT yes`）
- T04 評審 P1「入帳紀錄在換客戶後消失」查證不實：controller 從未清除這個清單。原因是寫作者為了塞進第一屏，把清單高度從 120px 縮到 92px，最舊的一筆被擠出可視範圍，也沒有提示
- T04 兩位評審共同指出：狀態訊息在狀態改變後沒有更新（已修正的錯誤仍顯示）、送出結果顯示在離按鈕很遠的一行、送出前看不到入帳目標
- I04 都是 P3：分頁面板固定高度留下大片空白、欄寬不均、同一資訊重複出現

### 第 5 輪改進 → skill 3.8.0（文件部分）

- SKILL.md 檢查清單新增：訊息跟著狀態更新、結果顯示在觸發它的控制項旁；不可撤回的動作旁要看得到作用對象；面板不要用固定高度留下大片空白；為了第一屏，縮減次要區塊而不是把清單縮到資料悄悄被擠出畫面
- 預覽新增量測規則 `covered-content`（`6747f59`）：被有實心背景的 sticky／fixed／absolute 元素蓋住的文字或控制項。showcase 加 fixture 共 51 次 render，0 個誤報，另抓到 1 個真的（dashboard 的浮動按鈕蓋住表頭）
- 查證 T03「固定動作列蓋住歷程」：其實沒有被蓋住。歷程在 `<center autoscroll>` 捲動區的折疊線以下，因此新規則不會對 T03 報告。T03 真正的問題和 I03 一樣，都是第一屏放不下

## 第 5 輪（2026-12-18）：T05、I05 × skill 3.8.0＋launcher 2.0.1

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T05 | 0, 15 → 0, 15 | 31.0 → 31.1 | 都沒提高 |
| I05 | 0, 15 → 0, 15 | 31.0 → 31.6 | 都沒提高 |

- 至今 10 個案例的功能都已滿分，所以功能這一項只能記「沒提高」。美觀集中在 29.5–31.6
- T05 兩位評審都判 P2：套用篩選後，欄位標題的件數仍是全部資料的數字
- I05 兩位評審都判 P2：選取的人被收合在分支裡，看不出他在哪；展開／收合按鈕只有 16–18px，而且和方塊的點擊區重疊

### 第 6 輪改進 → skill 3.9.0（文件部分）

- SKILL.md 檢查清單：篩選旁的件數和合計要跟著篩選，否則要註明是全部；小控制項至少 24×24px，且不和其他點擊區重疊；選取項被收合、篩選或換頁藏起來時，要標出它的位置，或清除選取
- 查原因：T05、I05 的寫作者在最終回報都說「點擊、拖曳、篩選沒測，render 只有初始狀態」，而評審剩下的問題多數出在互動之後的狀態。實測 launcher 2.0.1 的 `--run-controllers --click '$expandAll'`：CONTROLLERS 是 executed，但 Composer 的 `@Listen` 沒有執行，畫面沒變，報告也寫 `server event`。已請 zkidea-c5 讓 `--run-controllers` 模式處理 `/zkau` 事件。依 D26，下一輪等這個 jar
- 預覽新增提示性規則 `below-fold`（`0852f94`）：列出有標題、但標題或大部分內容不在第一屏的區塊（看視窗，也看捲動容器）。T03 會報 `heading "Workflow history" | 36 of 378 px visible`。I03 不會報，因為它只有最後一列被切。showcase 18 次 render 共 3 行；`--fail-on-layout` 不計入
- zkidea-c5 回覆：讓點擊能觸發 server 事件，會推翻 launcher 規格 L-1（只畫第一屏），必須先由使用者核可（D31）。規劃的版號是 2.1.0，用 `X-zk-preview-au: live` 標頭表示支援

### 第 6 輪改進 → skill 3.9.0＋launcher 2.1.0

- launcher 2.1.0（zkidea-c5，sha256 `de435706…`）：`--run-controllers` 且 controller 成功執行時，頁面保持 live，`/zkau` 事件真的會跑 `@Listen` 和 `@Command`。頁面回應帶有 `X-ZK-Preview-AU: live` 標頭
- 預覽（`d396576`）：在 live 頁面上，點擊回報 `ok (server)`，會等 `/zkau` 回應處理完才截圖；新增 `--type '$id=text'`，和 `--click` 依命令列順序執行。實測 I05 `--click '$expandAll'` 後，人資部門分支確實展開了
- SKILL.md：在 live 頁面上，用 `--click` 和 `--type` 像使用者一樣走到各個狀態（選取、篩選、送出會被拒絕的輸入）
- 也包含：`below-fold`（`0852f94`），以及第 5 輪新增的檢查清單規則（`668d4b7`）

## 第 6 輪（2026-12-18）：T06、I07 × skill 3.9.0＋launcher 2.1.0（I06 是保留組，跳過）

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T06 | 0, 16 → 0, 16 | 31.0 → 32.0 | 都沒提高（美觀差距 < 2） |
| I07 | 0, 12 → 0, 12 | 30.0 → 30.0 | 都沒提高 |

- 寫作者開始走互動狀態：T06 用了 24 次 `--click`、4 次 `--type`；I07 用了 8 次 `--click`、2 次 `--type`。但多數點擊卡在定位器上。寫作者照 ZUL 的寫法下 `radio[label="Escalated"]`、`checkbox[label="…"]`，結果是 `no match`；`$queueRows > row:nth-child(2) button` 則出現 SyntaxError
- 問題的嚴重度往下降：T06 已經沒有 P1、P2（兩位評審都沒有），I07 只有 1 個 P2。剩下的多是 P3
- I07 的 P2「0% 進度條仍有綠色一小段」：以同樣的 CSS 和 `value="0"` 在 ZK 11 重現，bar 是空的，問題不在 ZK，不寫成規則
- T06 評審：通話結束後標題和計時器樣式沒變；備註欄只有 placeholder，沒有標籤

### 第 7 輪改進 → skill 3.10.0＋launcher 2.1.0

- SKILL.md 檢查清單：狀態改變時，標題和計時器等即時數值也要跟著更新；每個輸入欄都要有看得見的標籤
- 預覽定位器（`cfcf60e`）：`$id >`／`+`／`~` 組合可用；ZUL 元件寫法（`radio[label="…"]`）在 CSS 找不到時改用 ZK 自己的 `jq('@radio…')` 解析；新增 `text=`；找不到時列出最多 5 個 `try:` 候選。在真實頁面實測：T06 原本失敗的三步，依序重下後都是 `ok (server)`；I07 的 checkbox 點下去，進度從 45% 變 55%

## 第 7 輪（2026-12-18）：T07、I08 × skill 3.10.0＋launcher 2.1.0

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T07 | 0, 17 → 0, 17 | 29.0 → 31.0 | **美觀提高**（+2.0，達到門檻）；功能已滿分，沒提高 |
| I08 | 0, 12 → 0, 12 | 31.0 → 30.5 | 都沒提高 |

- 定位器修好後，點擊大多成功：T07 有 55 次 `ok (server)`、1 次 `no match`；I08 有 11 次 `ok (server)`、7 次 `no match`
- 兩位評審都提、而且檢查清單其實已經寫了的問題：固定高度的表格切掉半列，又沒有捲軸或筆數提示（T07，P1＋P2，headless Chrome 的捲軸是 overlay，截圖裡看不到）；Back 和 Next、不可撤回的 Activate 用同樣的主要按鈕樣式（T07，P2）；樹狀展開箭頭只有約 6px，對比又低（I08，P2）；全部展開後總計列被第一屏底緣切掉（I08，P2）
- 第 8 輪的方向：把前三項做成預覽可量測的規則（`cut-rows`、`small-target`、`flat-buttons`），子代理進行中，雜訊太高的就放棄

### 第 8 輪改進 → skill 3.11.0＋launcher 2.1.0

- 預覽新增三條規則（`efd3c4a`），三條都保留，showcase 9 頁都是 0 筆：
  - `cut-rows`（缺陷）：沒有畫出捲軸的捲動容器把列截掉，而且至少一半的列看得到。只露一兩列的長清單本來就明顯要捲，不報
  - `small-target`（缺陷）：點擊區小於 24×24px。純文字連結、停用的控制項、位在更大點擊區內的元素都豁免
  - `flat-buttons`（提示）：同一組裡外觀完全相同的彩色填色按鈕
- 在真實頁面實測：T07 進到 step 1 後會報 `cut-rows | listbox#numberList | 4 of 8 rows visible` 和 Back／Next 的 `flat-buttons`；I08 會報 Expand all／Collapse all。I08 的樹狀箭頭放在可點的整列裡，所以 `small-target` 不報（和評審意見不同，整列可點擊的設計是合理的）

## 第 8 輪（2026-12-18）：T09、I09 × skill 3.11.0＋launcher 2.1.0

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T09 | 0, 15 → 0, 15 | 31.0 → 28.5 | 都沒提高（美觀下降） |
| I09 | 0, 12 → 0, 15（重評後） | 26.0 → 29.0 | **兩者都提高**：基準輪 F2–F4 的「method binding 沒更新」已經消失（3.5.0 加入的 MVVM binding pitfalls 有效） |

- I09 首評有 4 項 untestable。查證後是評分程式的問題：`ab_judge_lib.type_into` 清空欄位的動作太快，ZK 偶爾沒有送出 onChange（新交付 7/20、舊交付 1/20）。按 Tab 前停 150ms 後是 0/40（`fix(cleanroom)` commit）。I09 的 func.py 另外做了修正：回填失敗時保留 fail，不再被改成 untestable
- T09 寫作者看到 `flat-buttons` 卻沒修，理由是「三個週按鈕都不是主要動作」。他不知道 ZK 的預設按鈕本身就是 primary 樣式。評審另外指出：刪除預約的按鈕和 Close 長得一樣、Duration 選單提供排不進去的時段、衝突訊息沒說和哪一筆衝突、「Cancel」在同一頁有兩種意思

### 第 9 輪改進 → skill 3.11.1

- SKILL.md Step 2：寫按鈕時就決定樣式，預設 `<button>` 就是 primary，只給每個 view 或 dialog 的主要動作用；`flat-buttons` 的說明補上「沒有主要動作的一組也要換 variant」
- 檢查清單：已知限制時只提供合法選項；拒絕訊息要說衝突對象和可行的做法；同一個詞在一頁只有一個意思

## 第 9 輪（2026-12-18）：T10、I10 × skill 3.11.1＋launcher 2.1.0

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T10 | 0, 12 → 0, 16（全過） | 27.5 → 30.5 | **兩者都提高**：基準輪的 `event.value` 被當成 String 的缺陷已經消失（3.5.0 的規則有效） |
| I10 | 0, 15 → 0, 15（重評後） | 26.5 → 28.0（重評後） | 都沒提高 |

- I10 首評有 9 項 untestable，原因是評分程式的 `find_control` 只往上找 4 層。新交付用 `hlayout` 包 `vlayout`，ZK 會為每個子元件多包一層 inner div，所以控制項在第 5 層。改成 8 層：條件仍是「只含一個控制項的最近祖先」，往上找的層數變多不會找錯。同樣的寫法也修了 I06、I11、I12。I01–I04 的 value-after-label、I06 的購物車數量、T07 的 radio，往上找的條件不同，而且都沒失敗過，所以沒動
- I10 首評的美觀 31.5 是評審在評分程式卡住、沒看到後面幾個畫面時打的；重評時評審看到完整流程，分數是 28.0。這是評審看到的畫面不同，不是單純的評分雜訊
- 寫作者又把量測到的缺陷講理由放掉：T10 的最終報告寫「tree 有自己的捲軸」，留下 `cut-rows`（截圖和 Mac 上都看不到捲軸，兩位評審都判 P2）。T10 的 P1 是總計到四位數時超出頁面邊緣，寫作者的 render 只到三位數

### 第 10 輪改進 → skill 3.11.2

- SKILL.md What to fix：量測到的缺陷不能講理由放掉，要嘛修，要嘛在最終報告列為未解決；只有 `below-fold`、`flat-buttons` 這兩個提示可以附理由保留（`a9d566d`）
- 檢查清單：會隨使用者輸入變大的數字，至少要多留一位數的空間（`f594099`）

## 第 10 輪（2026-12-18）：T11、I11 × skill 3.11.2＋launcher 2.1.0

| 案例 | 功能（錯誤, F+V） | 美觀 | 和上一次比 |
|---|---|---|---|
| T11 | 0, 16 → 0, 7 | 29.0 → 22.0 | 都沒提高（**退步**，評審判 2 個 P0） |
| I11 | 0, 14 → 0, 14 | 31.5 → 30.5 | 都沒提高 |

- T11 是頁面的真實缺陷，不是評分程式的問題。舊交付在新的評分程式下仍是 13/13，所以和 `type_into` 的修改無關。ViewModel 從 `@ContextParam` 的 `InputEvent.getValue()` 取金額，再判斷 `instanceof BigDecimal`；但 event 帶來的是 `"100"` 這個字串，所以每筆輸入都被設成 null，欄位也被清空。原有的陷阱說明只寫到 ZUL 端的 `event.value`，已補上 Java 端的寫法（`ee0bdcb`）
- T11 寫作者從沒在金額欄打過字（`--type '$x=1'` 回 no match 後就放棄了），最終報告老實列為 unchecked。子代理用 preview 試打字，截圖裡欄位確實是空的，所以 preview 能呈現這個缺陷；但 `ok (server)` 只代表 handler 有執行，不代表值有留住
- T11 每格後面的「…」：ZK `.z-row-content` 的 `text-overflow:ellipsis`，只要子元件超出 content box 0.4px，Chrome 就會畫出「…」。現有的 escapes-parent 規則有 2px 容差，所以沒抓到
- I11 兩位評審都說：1366×768 下，主要動作「Send reply」在第一屏以下

### 第 11 輪改進 → skill 3.12.0＋launcher 2.1.0

- controller-guidelines：Java 端的 `InputEvent.getValue()` 也是原始文字（`ee0bdcb`）
- 預覽（`1574aa6`）：`--type` 打完會回讀欄位值，值被清空或改變時標 `value changed`，被 ZK 錯誤框拒絕時標 `rejected`。在 T11 上重現：原本顯示 `ok (server)`，現在顯示 `typed '100', the field reads ''`。新增 `cell-ellipsis` 規則（缺陷），T11 上報 3 行，修法是給子元件加 `max-width:100%`。`below-fold` 也會報第一屏看不到的唯一彩色主要動作，I11 上報 `button "Send reply" ... 5 px below`。showcase 18 次 render 都是 0 筆
- SKILL.md：`ok (server)` 只代表 handler 有執行；`value changed`／`rejected` 就是要修或要回報的狀態
