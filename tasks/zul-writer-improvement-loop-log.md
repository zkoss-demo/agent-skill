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
