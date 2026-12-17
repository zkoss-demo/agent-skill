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

## 第 1 輪改進（進行中）

- skill（文件）：結束在最終標記的 render；逐一 render 需求描述的狀態；不過濾報告；不用 `sed -i`；設計品質檢查項；三個 MVVM 寫法規則
- skill（腳本）：`HIDDEN:` 給可用的定位字串；捲動區內的列不報 `clipped-text`；精簡 `NEXT:`；明確指定的 jar 只印一行；validate 擋下沒有 key 的 `@command` 參數
- launcher 需求 #1（zkidea-c5，2026-12-18）：`BINDINGS:` 要抓到 binder 會拒絕的註解參數語法
