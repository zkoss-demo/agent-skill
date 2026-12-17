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

**更正（2026-12-17，NS11）：5 項都是 binding 錯誤造成，F9 不是腳本誤判。** 把同一份交付物的 7 個 `@command`
移到 `onSelect`／`onChange`（其他不動，sandbox `cmdfix-S1-A`），同一支 `func-S1.py` 跑出 14/14，F9 也通過：
沒有明細時 `headerChanged` 沒執行，訊息沒更新，所以腳本看不到新文字。結論不變，只是 A 組的損失全部來自這一個錯誤。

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

## 7. SKILL.md 條件段落外移的對照（3.3.2 vs 3.3.3，2026-12-17）

目的：確認 3.3.3（`459ab8b`，條件段落移到 reference）沒有讓結果變差，特別是「額外狀態」那段（隱藏狀態、最大筆資料、輸入被拒）移出主檔後，額外畫面還有沒有照樣產生。
兩組都是 A 組，只差 skill 版本：old = tag `v3.3.2`（602870f），new = `459ab8b`。sandbox 在 `/Users/Shared/zul-writer-cleanroom/ab/s33-*`。
8 次寫作同時開跑；評審一次跑四個（S1 一批、S4 一批）。ZK 11.0.0 Beta、Sonnet 5.5 寫、Opus 5.5 評。

| 指標（run1、run2） | S1 old | S1 new | S4 old | S4 new |
|---|---|---|---|---|
| 功能項 | 13/14、14/14 | 14/14、14/14 | 6/12、0/12 | 12/12、12/12 |
| 畫面項 | 1/1、1/1 | 1/1、1/1 | 1/2、1/2 | 2/2、2/2 |
| 美觀與易用 /40 | 28、26 | 28、25 | 20、22 | 30、29 |
| P0 / P1 | 0/2、0/1 | 0/1、0/3 | 2/3、1/2 | 0/2、0/2 |
| 耗時（分） | 2.5、1.8 | 1.8、1.7 | 2.5、3.1 | 2.3、2.7 |
| 成本 USD | 0.44、0.41 | 0.37、0.41 | 0.45、0.55 | 0.44、0.48 |
| preview 次數（全部帶 `--run-controllers`） | 4、2 | 5、4 | 4、5 | 3、5 |
| validate 次數 | 5、2 | 6、3 | 2、3 | 3、3 |

- **S4 old 兩次的低分是交付物真的有錯，不是腳本誤判**（看過截圖與原始碼）：
  - old-2：`selectedItem="@bind(vm.customerChoice) @command('customerChosen')"`，`@command` 放在值屬性上不會執行，選客戶後兩個清單都空白。和 §6 S1 A 組是同一種錯。
  - old-1：發票清單的單號、日期、到期日、逾期天數欄全部空白；按 Allocate 跳出 ZK 錯誤框（`loadExpr is null for component <Label ...>`）。原因沒有再往下查。
  - 這兩種錯 3.3.2 和 3.3.3 都抓不到（validator 都還沒有對應的檢查），所以 S4 的差異是 run 之間的隨機變化，**不能算成 3.3.3 的功勞**。
- **額外狀態畫面**：兩組各只有 1 次（S4 old-2、S4 new-2）明說「暫時在 init 預選客戶後 render，之後改回」。兩組都沒有 run 跑「最大筆資料」和「輸入被拒」兩張。8 次都沒有讀 `preview-guidelines.md`。
  也就是說，這段規則放在主檔時（3.3.2）本來就很少被執行，移出去後也沒有變得更少。old-1 的空白欄位，只要在選了客戶的狀態下 render 一次就看得到。
- **判準達成**：new 在功能項、畫面項、美觀分數都不低於 old；成本 new 合計 1.70 USD／8.5 分，old 1.85 USD／9.9 分。
- **評審工具缺口**：old-1 的 ZK 錯誤框（標題 `ZK`）評審從截圖看到了，但 `func-S4.py` 的 `server_errors` 記 0，代表這種錯誤框沒被偵測到。
  **已修（`348fbd2`）**：錯誤框有 error 圖示，但文字沒有 "Exception" 也沒有 stack trace，所以沒有被判斷成 server 例外的正規式抓到；F6、F8 還把錯誤框文字當成頁面訊息判通過。
  正規式加上 ZK 附在 binding／EL 錯誤後的位置格式（`for component <Label z_zj>`、`[file:…, line:124]`），`feedback_after` 也不再把 server 錯誤框當成頁面訊息。
  重評 old-1：6/12 → **3/12**，錯誤框 0 → 8；S4 new-1 仍 12/12、S1 new-1 仍 14/14。上表保留原數字。

## 8. 3.3.3 加上 D20 修正後的 A 組確認（S1、S4 各 1 次，2026-12-17）

skill：`9f4dac6`（3.3.3：§7 的條件段落外移，加上 `@command` 規則、略過隱藏目錄、省略號截斷的量測修正）。sandbox `n11-S1-A`、`n11-S4-A`，評審埠 18131、18132。

| # | 維度 | S1 A（pilot2 → 本次） | S4 A（pilot2 → 本次） |
|---|---|---|---|
| 1 | 總耗時 | 2.1 → 2.0 分 | 2.3 → 3.2 分 |
| 3 | 交付殘留錯誤 | 0 → 0 | 0 → 0 |
| 4 | 成本 | 0.439 → 0.383 USD | 0.455 → 0.517 USD |
| 4 | 成本（扣掉基本 context） | 0.325 → 0.330 USD | 0.346 → 0.462 USD |
| 5 | 功能項 | 9/14 → **14/14** | 12/12 → 12/12 |
| 6 | 畫面項 | 1/1 → 1/1 | 2/2 → 2/2 |
| 7 | 美觀與易用 | 25 → 27／40；P0 2 → 0、P1 3 → 2 | 31 → 28／40；P0 0 → 0、P1 0 → 1 |
| — | render 次數 | 3 → 4 | 3 → 7 |

- **S1 的 binding 錯誤沒有再出現**：交付物 8 個 `@command` 全在 `on*` 屬性。單次 run，不能說是新規則的功勞（validate 這次沒有報這條，模型第一次就寫對了）。
- **基本 context 從約 0.11 降到 0.05**：§7 的 8 次 run 在約 10 分鐘前寫入了 cache，這兩次讀到了它。這正是 D19 要避免的情況，所以總成本不能直接比，表中另列扣掉基本 context 的數字。
- **S4 多花約 0.12**：render 從 3 次變 7 次，程式碼輸出也多約 0.04。單次 run，無法判斷是版本差異還是隨機變化。
- **P1 都在預覽畫不到的狀態**：S1「刪除按鈕在表格右邊被切掉一半」（有明細時）、S4「錯誤訊息蓋住負數的 Remaining」（輸入超額時）。S1 另一個 P1 是「數量 0」截圖的時機誤判（§2 第 8 點）。
- **評審腳本修正**：S1 這次把狀態做成右上角的徽章（沒有「Document Status」標籤），`func-S1.py` 4 項判無法測。
  加了備用讀法：找不到標籤時，取畫面上唯一一個文字正好是 `Drafted`／`Completed` 的可見元素；找到 0 個或多個仍判無法測。
  有標籤的頁面走原本的路徑，所以之前的結果不變。修正後 14/14。

## 9. 3.3.4 的 `NEXT:` 提示有沒有用（S1、S4 各 2 次，2026-12-17，D3 = A）

skill：`019f32c`（3.3.4：controller 有執行、畫面上卻還有隱藏或空的區塊時，預覽印一行 `NEXT:`，請 agent render 選了資料後的狀態）。
sandbox `s34-*`，4 次寫作同時開跑，評審埠 18141–18144。評審用 `348fbd2` 之後的判分腳本（見 §7 末），S4 兩次另用下面的正規式擴充重跑功能項。

| 指標 | S1-1 | S1-2 | S4-1 | S4-2 |
|---|---|---|---|---|
| 功能項 | 14/14 | 14/14 | 12/12 | 11/12（F4） |
| 畫面項 | 1/1 | 1/1 | 2/2 | 2/2 |
| 美觀與易用 /40 | 26 | 25 | 30 | 24 |
| P0 / P1 | 0/3 | 0/3 | 0/0 | 1/3 |
| 耗時（分） | 1.4 | 1.4 | 2.6 | 2.1 |
| 成本 USD | 0.35 | 0.36 | 0.50 | 0.46 |
| preview 次數（全部帶 `--run-controllers`） | 3 | 3 | 4 | 5 |
| 印出 `NEXT:` | 有 | 有 | 有 | 有 |
| 照 `NEXT:` render 選了資料後的狀態 | 否 | 否 | **是** | 否 |

- **提示有出現，但多半被略過**：4 次都在第二次 render 看到 `NEXT:`，只有 S4-1 照做（在 ViewModel 暫時預選、render、再改回，並看到逾期標示、負數 Remaining、超額錯誤）。
  另外 3 次接著修 `LAYOUT:` 的欄寬就交件，結尾都說「只 render 了空的初始畫面，沒看到互動後的狀態」。S4-2 還寫「預覽做不到 server round-trip」，與 `NEXT:` 的內容相反。
  §7 的比例是 8 次中 2 次，本次 4 次中 1 次，**沒有變多**。
- **S4-2 的真錯沒被 skill 抓到**：ZUL 裡寫成 `onChange="@command(\'amountChanged\', item=item)"`（反斜線是寫作 agent 用 python heredoc 改檔時留下的），
  改金額就跳 ZK 錯誤框「Failed to parse the expression [${\'amountChanged\'}]」。validate 全過，初始畫面的 render 也不會觸發事件，所以看不到。
  就算照 `NEXT:` 預選資料 render，也不會觸發 onChange，這個錯一樣抓不到。
- **判分腳本再補一個缺口**：這個錯誤框的文字沒有位置資訊，`348fbd2` 的正規式仍漏掉（第一次評審記 0 個錯誤框）。
  再加上 `Failed to parse the expression` 與 `${…}`（頁面自己的訊息不會含這兩種）。重跑：S4-2 錯誤框 0 → 1，F4 標成 server error；S4-1 仍 12/12、0 個錯誤框。
- **與 §7 new（3.3.3）比較**：功能項、畫面項、美觀分數大致持平（S4-2 因上述錯誤較低），成本合計 1.67 USD／7.5 分（§7 new 1.70／8.5）。`NEXT:` 沒有增加成本，也沒有帶來可見的品質差異。

## 10. 3.4.0 的 `BINDINGS:` 區塊有沒有讓寫作 agent 修 binding 錯誤（S4 兩次，2026-12-17，D10 = A）

skill：`d466fc0`（3.4.0：每次 render 成功後，preview 會請 launcher 用 ZK 自己的 parser 檢查整頁 binding，印出 `BINDINGS:` 區塊）。
launcher：還沒發佈的 `zk-preview-launcher-2.0.0+159-61cf2ae.jar`（sha256 `3d097a06…cca0b`），由 `run-ab.sh` 新增的 `ZUL_WRITER_LAUNCHER_JAR` 傳進 sandbox，指紋記在 `<run>.out/launcher-jar`。
這個 jar 沒有正式版號，依版號才開的功能（`LISTENERS:`、classpath 檔、zk.xml）在這輪是關的，所以品質數字不能直接跟 §9 對照。
sandbox `s40-S4-1`、`s40-S4-2`，兩次同時開跑，評審埠 18151、18152，評審用 `d540ebb` 的判分腳本。

| 指標 | S4-1 | S4-2 |
|---|---|---|
| 功能項 | 12/12 | 12/12 |
| 畫面項 | 2/2 | 2/2 |
| 美觀與易用 /40 | 30 | 31 |
| P0 / P1 | 0/0 | 0/0 |
| ZK 錯誤框 / console 錯誤 | 0 / 0 | 0 / 0 |
| 耗時（分） | 2.7 | 3.3 |
| 成本 USD | 0.55 | 0.58 |
| preview 呼叫次數（含第一次的 `--size` 錯誤） | 8 | 8 |
| 輸出裡看得到 `BINDINGS:` 的次數 | 4 | 4 |
| 寫出 binding 錯誤 | **是**（1 個） | 否 |
| 照 `NEXT:` render 選了資料後的狀態 | 是 | 否 |

- **抓到並修好一個真錯**：S4-1 在 template 裡寫了 `value="@load(inv.overdue ? inv.daysOverdue += ' days' : 'Not due')"`。
  第二次 render 印出 `! line 102 <label> value=@load: @load has no value; an '=' inside the expression is read as a named argument  [in template]`。
  寫作 agent 接著把運算式搬到 Java 的 `Invoice.getDaysOverdueText()`，ZUL 改成 `@load(inv.daysOverdueText)`，下一次 render 變成 `0 problems`。
  中間有一次 render 仍是 1 problem：那次它的 python 改檔腳本 assert 失敗，檔案根本沒寫進去，不是修錯。
  這種錯在 3.3.4 以前看不到：頁面照常 render，只是逾期天數那格是空的。在 template 裡，空資料的首屏 render 也畫不出來。
- **最終交付物**：用新 jar 重新預覽兩份最終版本，都是 `BINDINGS: 0 problems`。評審也沒看到 ZK 錯誤框。
- **寫作 agent 會過濾 preview 的輸出**：兩次都會改用 `| grep -A8 -e LAYOUT -e WARN` 這類指令只看想看的區塊。
  S4-1 後面 3 次 render 的過濾條件沒有包含 `BINDINGS`，所以看不到這個區塊。S4-2 主動把 `BINDINGS` 加進過濾條件（`grep -E -A4 "LAYOUT|BINDINGS|CONTROLLERS"`）。
  這次的錯在 S4-1 開始過濾之前就修好了；但如果錯是在過濾之後才寫出來，就會被漏掉。
- **從 3.3.3 起，每次寫作的第一個 preview 都會猜 `--size` 而失敗**：本輪 2/2；回頭查逐字稿，§7 的 new 組 4/4、§9 4/4，3.3.2（§7 old 組）0/4。
  原因是 3.3.3 精簡 SKILL.md 時把旗標名稱移到 reference 檔，只留下「default 1280x900 (`SIZE:`)」。這次已在 SKILL.md 補回 `--width W --height H`，並註明沒有 `--size`。3.4.0 還沒發佈，所以不另外升版號。
- **與 §9 S4 比較**：功能項 12/12 兩次都達到（§9 有一次 11/12），美觀分數 30／31（§9 30／24）。成本合計 1.13 USD／6.0 分（§9 S4 兩次 0.96／4.7）。
  只有兩次樣本，而且 LISTENERS 是關的，不能拿來判斷品質有沒有變好。這輪真正證實的是：寫作 agent 看到 `!` 會照著修，修完會重新 render 確認。
- **後續**（`tasks/binding-syntax-rules.md`）：用新 launcher 檢查 21 份 MVVM 交付物，17 份沒問題。錯誤只出在 ZK 註解特有的三條規則：`@command` 放在 value 屬性（2 份，都是 3.3.3 以前）、`+=` 沒加括號（2 次）、`\'`（1 份）。
  skill 原本沒有教這些，已在 SKILL.md Step 2 加入，`WARNINGS:` 也會重複列出 binding 問題數（D11 = A）。
