# zul-writer 有無對照實驗：執行記錄

計畫：[`zul-writer-ab-comparison.md`](zul-writer-ab-comparison.md)。本檔記每次執行的結果，以及執行中發現、已回寫到計畫的修正。
第一階段起的正式結果依計畫 §7 的格式寫在 `tasks/zul-writer-ab-results.md`。

## 1. Pilot（S1，兩組各 1 次，2026-12-16）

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

## 2. Pilot 對計畫的修正

每一點都已寫進計畫（2026-12-17 確認）：

| 點 | 計畫中的位置 |
|---|---|
| 1 隔離 | §2.2（sandbox 在 `$HOME` 之外）、§5 runner 項（`env -i`、上層有 CLAUDE.md 就拒絕） |
| 2 安全上限 | §5 runner 項（30 分鐘） |
| 3 功能腳本的穩定性 | §4.2 輸入方式 |
| 4 impeccable 的用法 | §3.1、§3.2 |
| 5 評審只有 Read 工具 | §4.3 |
| 6 過程錯誤的解讀 | §1、§3 維度 2（D16：不計分） |
| 7 功能項分不出差別 | §2.1、§5（D14：題目加難） |
| 8 截圖狀態造成的誤判 | §6 已知殘留風險 |

1. **隔離**：`claude -p` 的參數擋不住 `~/.claude/CLAUDE.md`、Orca plugin（由環境變數帶入）；改為 `env -i`＋獨立設定目錄。
   **2026-12-17 補正：** 這樣仍擋不住 `~/.claude/CLAUDE.md`。Claude Code 會讀工作目錄每一層上層的 CLAUDE.md，而 sandbox 在 `$HOME` 底下，`$HOME/.claude/CLAUDE.md` 就是其中一層。實測結果：在 `~/Documents/...` 的 sandbox 會讀到這個檔並引述 `withjdk.sh` 那行；同樣設定放在 `/Users/Shared/...` 就讀不到。slim A/B 有 4 輪 writer 呼叫了 `withjdk.sh`，也有 writer 用中文回覆。兩組都受影響，所以 D28 的結論不變。已把 sandbox 根目錄移到 `$HOME` 之外，`run-ab.sh` 遇到任何一層上層有 CLAUDE.md 會直接拒絕執行。帳號同步的 skills（`anthropic-skills:*`）仍會出現；兩組相同，沒有處理。
2. **安全上限**：pilot 最長 3 分鐘，上限定為 30 分鐘。
3. **功能腳本的穩定性**：初版用 `fill()` 填值，同一頁面重跑結果會變（F6、F8 時過時不過）。改成逐字輸入、離開欄位後等 ZK 回應，兩組各重跑 4 次結果完全一致。
4. **impeccable 的用法**：完整的 `critique` 需要讀原始碼、跑 detector、開瀏覽器，違反「評審只看截圖」。改為只用它的評分標準（`critique-rubric.md` 的 Nielsen 10 項＋`critique.md` 的 P0–P3 定義），由只看截圖的評審 session 打分。negative control 通過，表示這個用法分得出好壞。
5. **評審 session 只有 Read 工具，無法列目錄**：第一輪 7 次評審全部回報「看不到截圖」（沒有亂編分數）。改為在 prompt 列出每張截圖的檔名。
6. **過程錯誤的解讀**（後來由 D16 改為不計分）：B 組 0 次是因為它從頭到尾沒有驗證，不是因為寫得比較好；A 組的 1 次是預覽抓到、並修掉的 bug。報告中這一維度必須和 #3、#6、#7 一起讀，不能單獨判讀為「B 較好」。
7. **功能項分不出差別**：S1 兩組 10/10。實際差別出現在畫面（頁首被截斷、按鈕被切掉）與一個需求驗收標準沒涵蓋的 bug：B 組三行選了不同產品，三個下拉框卻都顯示同一個產品（ZK 多個 combobox 共用同一個 model 的典型錯誤）。這個 bug 由 impeccable 評審從截圖抓到（P0／P1）。
8. **截圖狀態造成的誤判**：「Quantity 輸入 0」那張截圖裡，被拒絕的 0 還留在欄位中、金額沒變，兩組的評審都把它當成「畫面與資料不一致」的 P1。兩組都受影響，但屬於雜訊。

## 3. 功能項分不出差別代表什麼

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

## 4. 第一階段的準備（2026-12-16）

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

## 5. ZK 11 pilot（S4，兩組各 1 次，2026-12-16）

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

**這次修掉的 `func-S4.py` 問題**（修完後三個參考頁面結果與 §4 相同：正常 12/12；5 錯誤版 F2、F4、F7、F8、F11、F12 不通過；3 錯誤版 F8、F11 不通過）：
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

## 6. 第二次 pilot（skill 3.3.2；S1、S4 兩組各 1 次，2026-12-17）

目的：skill 更新到 3.3.2 後重跑 pilot，並分析 A 組的成本（分析見 [`zul-writer-skill-cost.md`](zul-writer-skill-cost.md)）。
A 組 skill 取自 tag `v3.3.2`（602870f，`.skill-ref` 有記錄）。sandbox 在 `/Users/Shared/zul-writer-cleanroom/ab/pilot2-*`，第一次在 `$HOME` 之外執行，寫作 session 讀不到個人 CLAUDE.md。
4 次寫作同時開跑；ZK 11.0.0 Beta、Sonnet 5.5 寫、Opus 5.5 評。評審 8 個 session 合計 1.39 USD。

| # | 維度 | S1 A | S1 B | S4 A | S4 B |
|---|---|---|---|---|---|
| 1 | 總耗時 | 2.1 分（14 回合） | 1.0 分（6 回合） | 2.3 分（14 回合） | 1.4 分（6 回合） |
| 2 | 過程錯誤（不計分） | 0 | 0 | 0 | 0 |
| 3 | 交付殘留錯誤 | 0 | 0 | 0 | 1：選客戶就跳出 `LocalDate cannot be cast to java.util.Date`，和第一次 S4 pilot 的 B 組同一個錯 |
| 4 | 輸出 token／cache 讀／成本 | 14.7k／511k／0.44 USD | 9.7k／130k／0.26 USD | 17.8k／391k／0.46 USD | 12.2k／135k／0.30 USD |
| 5 | 功能項 | 9/14 | 13/14 | 12/12 | 0/12（server 錯誤之後全部判不通過） |
| 6 | 畫面項 | 1/1 | 1/1 | 2/2 | 2/2 |
| 7 | 美觀與易用 | 25/40；P0 2、P1 3 | 29/40；P0 0、P1 1 | 31/40；P0 0、P1 0 | 21/40；P0 1、P1 6 |

**S1 A 組有 5 項不通過，其中 F3、F5、F6、F13 是交付物真的錯**：ZUL 寫成
`selectedItem="@bind(vm.vendor) @command('vendorChanged')"`，產品與單價欄也一樣。`@command` 放在值屬性上不會執行，
所以 `vendorChanged`、`productChanged`、`amountChanged` 都沒跑：選了 Vendor 後 Currency 仍空白，選了產品後 UOM、單價不帶入，金額與總計停在 0。
model 裡的值其實是對的，刪掉一行讓整張表重畫後金額就正確（F7 看到 26.25），只是畫面沒有收到通知。
評審從截圖抓到同一件事（P0 2 個：金額與總計停在 0）。這種錯可以編譯、初始畫面也正常，skill 的 validate（全部通過）和預覽（只畫初始畫面，明細是空的）都看不到。
F9 的前半（沒選 Vendor 按 Complete）有擋下並列出原因；後半（只選 Warehouse、沒有明細再按 Complete）腳本沒偵測到新訊息，狀態仍是 Drafted。
腳本只認「按下後新出現的文字」。如果畫面上留著和前一次相同的訊息，就會判成沒有回應，所以這一項可能是腳本誤判，**尚未確認**。
其餘 4 項（F3、F5、F6、F13）確定是上面的 binding 錯誤造成。

**S1 B 組 F8 不通過**：數量輸入 0 或 -1 時，只把欄位變紅，沒有文字訊息。

**`func-S4.py` 的腳本錯誤（已修）**：S4 A 組的 Customer 是 `selectbox`（原生 `<select>`），只有 4 個客戶。
`scan_customers` 會試第 0 到第 7 個客戶，靠「選項不夠」的訊號停下來；`pick()` 對 combobox 有這個檢查，對原生 select 沒有，
所以選第 5 個時 Playwright 等到逾時，全部判成無法測。`ab_judge_lib.pick()` 補上同樣的檢查後重跑：12/12。
這個修改只影響「原生 select 選項不夠」的情況，那種情況以前一定逾時，所以不影響之前的結果。錯誤的那次結果保留在 `pilot2-S4-A.judge/func-scriptbug/`。

**skill 的另一個 bug**：A 組兩次都跑了 `inspect-project.py`，回報 `PATTERN: mixed`、`USE: mvc`。
原因是 `detect-pattern.py` 掃描 `.zul` 時沒有略過 `.claude/`，把 skill 自己的範本（`.claude/skills/zul-writer/assets/*.zul`）當成專案頁面。
把 skill 裝在專案層級的使用者都會遇到。兩次 A 組都照 BRIEF 用 MVVM，沒有被誤導。

**和第一次 pilot 比較**：
- S4 的差異和第一次相同：B 組再次踩到 `LocalDate` 錯誤，A 組沒有。
- S1 這次反過來：A 組功能 9/14、B 組 13/14。n=1，還不能下結論。但它顯示 skill 的驗證工具抓不到「操作後才出錯」的 binding 錯誤，和執行記錄 §3 的第三個假設一致。
