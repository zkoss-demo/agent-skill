# 設計：渲染「改過一兩個檔案」的頁面版本（G10）

狀態：已核准並實作（D44 = A 先寫設計文件；D45 = A 照設計實作），3.26.0。Branch：`zk-11`。

## 問題

要回答「如果改成這樣，畫面會怎樣」，今天的 preview 做不到，除非直接改使用者專案裡的檔案。

| 出處 | 想看的變化 | 今天的做法與代價 |
|---|---|---|
| 除錯評測 C4 | template 名稱修正後，9 個 cell 是否正常顯示 | 手動 A/B：改原檔、render、再改回來 |
| 除錯評測 C5 | ViewModel 欄位預設值改成 `true`，被隱藏的 div 是否出現 | 手寫 helper、手動編譯 VM 副本，花了 20 個工具呼叫、4 分鐘 |
| 除錯評測 C6 | 重複的 id 改掉後，頁面是否就能正常顯示 | 改原檔再 render |
| 試驗 I04（Step 6） | 空資料、長資料、捲動等狀態 | 4 條檢查「無法檢查」：範例資料是固定的，驗證者又不能改程式 |

三個除錯案例都被評為同一個缺口（G10，出現 3 次）；I04 則是 Step 6 唯一一類到不了的狀態。

## 實測（2026-12-23，launcher 2.1.0）

1. **ViewModel 副本放在 classpath 最前面，就會取代專案自己的類別。** 把 `AmountViewModel` 的初始值從 40 改成 77，用 `javac` 對專案 classpath 編譯到暫存目錄，再把該目錄放在 `--classpath` 第一個：同一頁的輸入框和 Model value 顯示 77；不放時顯示 40。`--run-controllers`，`CONTROLLERS: executed`。不需要改 launcher。
2. **頁面副本放在 docroot 外面會壞掉。** 把 `include-literal-src.zul` 複製到暫存目錄、`--webapp` 指向那裡：`STATUS: render-error`，`Page not found: /preview-fixtures/include-fragment.zul`。`WEB-INF/zk.xml` 也一併失去。
3. **用符號連結組一個暫存 docroot 就可以。** 暫存目錄裡，每個頂層項目都連結回真正的 docroot；目標檔案所在的目錄改成實體目錄，裡面其他檔案也用連結，只有被改的頁面是實體檔案。結果 `STATUS: ok`，include 的片段正常載入，`ZKXML:` 讀到（經連結的）`WEB-INF/zk.xml`，畫面上是改過的文字。launcher 本來就會跟隨符號連結（`doc/decisions.md`〈Deliberate non-goal: symbolic links are followed〉）。
4. **直接複製整個 docroot 也可以，而且不需要連結。**（2026-12-24 補測）把 showcase 的 docroot（400 KB、62 個檔案）整個 `cp -R` 到暫存目錄，花 0.03 秒；再用副本蓋掉目標頁面，`--webapp` 指向複製出來的目錄：`STATUS: ok`、`ZKXML:` 讀到，LAYOUT 結果和實測 3 完全相同。

## 提議的介面

```
preview-zul.py page.zul --replace <專案中的檔案>=<改過的副本> [--replace ...] [其他選項照舊]
```

- 可重複。路徑左邊是專案裡原本的檔案，右邊是改過的副本（放在專案外，例如 scratchpad）。
- **docroot 裡的檔案**（`.zul`、css、圖片、被 include 的頁面）：把整個 docroot 複製到暫存目錄（實測 4 的做法），再把副本放到原檔的位置。被 render 的頁面本身也可以被取代。不用符號連結：複製在 Windows 上不需要任何權限，三個平台走同一條路。
- docroot 超過 200 MB 時（通常是裡面放了 `node_modules` 或大型媒體檔）先在報告裡說明複製花了多久，不拒絕執行。classpath 一律從原專案解析，不從複製出來的 `WEB-INF/lib` 解析。
- **`.java`**：用 render 所用的 JDK 旁的 `javac`，對已解析的專案 classpath 編譯到暫存目錄，放在 classpath 最前面（實測 1）。編譯失敗時，以使用錯誤結束（exit 3）並印出 javac 的訊息（路徑換回副本的路徑），不 render。
- 報告多一行，放在 `CONTROLLERS:` 前：
  `REPLACED: src/main/webapp/x.zul ← /tmp/x.zul; zwriter/ProductListViewModel.java ← /tmp/P.java (compiled)`
  有這一行時，`SUMMARY:` 也標註「variant render」，避免把副本的結果當成頁面本身的結果。
- 暫存 docroot 和編譯產物在結束時刪除（含中斷時的 `atexit`）。**不寫入使用者專案的任何檔案。**
- 行號：`LAYOUT:`、`BINDINGS:`、錯誤訊息裡的 ZUL 行號，指的是副本的行號。副本若增刪行，和原檔對不上；`REPLACED:` 行會提醒這一點。

## 技能文件怎麼用它

- **Step 5（除錯）**：「改了會怎樣」先用 `--replace` 試，確認有效再改原檔。取代今天「改原檔、render、改回來」的作法。
- **Step 6（驗證）**：驗證者仍然不准修改頁面。只有規格明列、但範例資料到不了的狀態（空清單、長文字、很多列），才可以用一份只改資料的 ViewModel 副本去 render，結果檔要寫明「用資料副本驗證」。這是測試用的資料替身，不是修頁面。
- `references/preview-guidelines.md` 加一節說明選項、`REPLACED:` 行和限制。

## 考慮過但不採用的做法

| 做法 | 不採用的原因 |
|---|---|
| A. 把副本暫時寫進專案 docroot，render 完再刪 | 會動到使用者專案；程序被中斷就留下檔案；開著的開發伺服器或 IDE 可能會讀到它 |
| B. launcher 新增「覆蓋單一檔案」的選項 | 要等 zkidea 另一次發版和重新鎖定 SHA-256；而實測 3 不用改 launcher 就做得到。只有在 docroot 大到複製不可行時才回頭考慮 |
| 用符號連結組暫存 docroot（實測 3） | 可行，但 Windows 上建立檔案符號連結需要開發者模式或管理員權限；複製（實測 4）一樣快、三個平台相同 |
| 只做 `.zul`，不做 `.java` | C5 和 I04 要改的正是 ViewModel 的狀態 |

## 風險與未知

- **Windows**：改用複製後不需要特殊權限，但手邊沒有 Windows 機器。可以在 GitHub Actions 的 `windows-latest` 上跑 preview 測試來實測（公開 repo 免費）；目前的 workflow 只有 `ubuntu-latest` 的 `validate-zul.yml`，preview 測試還沒有進 CI。
- **jar 裡的類別**：只測過 `target/classes` 裡的類別被取代；類別在 jar 裡時是否同樣被取代，實作時要補測。
- **需要 JDK 的 `javac`**：preview 目前只要求 `java`。找不到 `javac` 時明確報錯。
- **Kotlin、Groovy 等其他語言**不在範圍內。

## 實作步驟與驗證

- [x] 1. `--replace` 參數解析與檢查：左邊必須是 docroot 內的檔案或 `.java`，兩邊都必須存在 → 驗證：錯誤的參數 exit 3，訊息說明原因（A67 測 docroot 外的檔案；缺 `=`、副本不存在由 argparse 擋下）
- [x] 2. 暫存 docroot（複製）＋ `REPLACED:` 行 → 驗證：新增 Layer A 測試，include 頁面的副本 render 成功、片段載入、`ZKXML:` 讀到、原始 docroot 沒有任何新檔案
- [x] 3. `.java` 編譯並放到 classpath 前面 → 驗證：新增 Layer A 測試，VM 初始值副本讓畫面顯示新值；編譯錯誤 exit 3；補測 jar 內類別的情況（A67；jar 情況手測：類別只在 jar 裡時 40 → 77）
- [x] 4. 文件：`preview-guidelines.md`、Step 5、Step 6 → 驗證：重跑 I04 的試驗案例，看那 4 條檢查是否變成可檢查，同時驗證者沒有修改頁面
  - 結果（2026-12-24，`ledger-replace.json`，I04-20261224-125007）：功能 10/10、美觀 34.0（上次 30.7）、P1 0；寫作者 USD 0.90 / 3.8 分鐘。驗證 18 pass / 0 fail / 2 無法檢查。**沒有驗證到 `--replace`**：這次寫規格的 subagent 在 *Assumptions* 寫「範例資料固定，所以沒有空資料的檢查」，根本沒列出需要資料副本的狀態；剩下 2 條無法檢查（C9、C10）是「捲動」，preview 沒有捲動步驟，和資料無關。原因是 `references/acceptance-spec.md` 還沒說「範例到不了的資料狀態可以用資料副本檢查」，見 D47。
  - D47 A 之後重跑（3.26.1，I04-20261224-151116）：規格從 20 條增加到 32 條，其中 17 條在 `Start` 寫明需要的資料（空清單、60 列、55 字元的名稱等）。驗證者對這 17 條都用 `--replace` 換掉 `CustomerData.java` 的副本來渲染，結果 **32 pass / 0 fail / 0 無法檢查**。上次卡住的「捲動」改用 60 列的資料副本，搭配點擊最後幾列來檢查。版面缺陷 3 個：L1 email 被截斷、L2 第 7 列被切掉一半且沒有捲軸、L3 feedback-far 只是提示。功能 10/10、美觀 33.6、P1 0；寫作者 USD 1.09 / 6.8 分鐘，總共 USD 1.68。
- [x] 5. 全套 preview 測試、regression、版本一致性；版本升 3.26.0（preview 91 條 0 失敗；regression、版本一致性與其他 6 套全過；commit 83112af）
