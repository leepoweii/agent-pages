---
name: draft-desk
description: 交給使用者的文件草稿（簡報以外：企劃、提案、規格、信件、會議紀錄、說明文件…）寫成 Markdown 放進草稿桌，背景開一個臨時編輯頁給他網址直接改字、留註解；他按「改好了，送出」程序就結束，agent 收到通知後用 git 看他改了什麼、處理 @comment 註解。觸發：寫文件／草稿／企劃／提案／規格／文案／信件草稿、「套用註解」「草稿桌」「draft desk」。簡報不走這支。
---

# 草稿桌（draft-desk）

使用者要能直接改 agent 寫的草稿，而不是看完再口頭轉述。簡報以外的文件草稿都走這裡。

- 程式：`scripts/app/`（`server.py` 只用 Python 標準函式庫；編輯頁 `web/` 是 Vite＋React＋Tiptap，打包好的 `web/dist` 隨 plugin 附上，執行只需要 Python）
- 草稿資料夾：`~/.claude/drafts/`（可開子資料夾分專案；`DRAFT_DESK_ROOT` 可改）
- 網址：`start.py` 會印出來。Tailscale 連線中就是 `http://<這台的 tailnet 名稱>:<埠>/d/<檔名>`，只收 tailnet 與本機的連線；沒裝或沒連線就只開給本機 `http://127.0.0.1:<埠>/d/<檔名>`。兩種都會印出本機網址。

## 設定（選填）

只有一個要選的值：使用者的名字。註解卡片顯示「<名字> → Claude」，頁面存檔的 git 作者是「<名字>（頁面）」。沒設定就用「使用者」。

- 設定檔：`cp config.example.json ~/.config/draft-desk/config.json`，填 `author_name`。也可以用環境變數 `DRAFT_DESK_CONFIG` 指到別的位置，或放在 skill 資料夾的 `config.local.json`。
- 環境變數（都選填，優先於設定檔）：

| 變數 | 預設 | 用途 |
|---|---|---|
| `DRAFT_DESK_AUTHOR` | 設定檔的 `author_name`，沒有就「使用者」 | 註解與存檔作者名 |
| `DRAFT_DESK_ROOT` | `~/.claude/drafts` | 草稿資料夾 |
| `DRAFT_DESK_PORT` | `0`（隨機） | 監聽埠 |
| `DRAFT_DESK_TIMEOUT_HOURS` | `24` | 沒按送出時多久自動結束 |
| `DRAFT_DESK_ALLOW` | `100.64.0.0/10,127.0.0.1/32,::1/128` | 允許連線的網段，其他回 403 |
| `AGENT_PAGES_TAILNET` | `1` | 設 `0` 就不碰 Tailscale，只給本機網址（三個 skill 共用） |

需要：Python 3、git；要從手機或別台開就要 Tailscale。macOS／Linux／Windows 都能跑。

## 交草稿

1. 寫 `~/.claude/drafts/<主題>.md`。段落之間空一行、段落不要太長；表格、清單、程式碼區塊都能在頁面上直接改。
2. **背景**跑（Claude Code：Bash 的 `run_in_background: true`）：`python3 <skill 資料夾>/scripts/start.py <主題>.md`（Windows 用 `python`）。一份草稿開一個臨時伺服器，埠號隨機。
3. 讀背景輸出的第一行網址，用 `curl -fsS -o /dev/null` 確認打得開，才把網址給使用者。網址前後留空白。
4. 等結束通知，不要輪詢：
   - 退出碼 0 → 使用者按了「改好了，送出」，照下一節處理他的修改與註解。
   - 退出碼 2 → 逾時（預設 24 小時）。改過的字都已存檔，一樣照下一節處理；要再給他改就重開一次。
   - 退出碼 1 → 找不到草稿或設定錯誤，看錯誤訊息。
5. 使用者沒按送出、直接在對話說「改好了」：先停掉自己起的那個程序（用 PID），再照下一節處理。

**要用時才啟動，不常駐**：macOS 上 launchd 起的 python 讀不到 `~/Documents` 這類受保護資料夾（全域 git hook 常放在那），存檔的 commit 會失敗；從對話裡啟動，伺服器繼承對話的權限。

## 處理使用者的修改與註解

草稿資料夾是 git repo：頁面每次存檔自動 commit（作者「<名字>（頁面）」），agent 直接改檔也會被記成「外部修改」。所以先看他動了什麼，不用整份重讀去猜：

```bash
git -C ~/.claude/drafts log -p --author='（頁面）' -3 -- <檔名>
```

註解在檔案裡長這樣，掛在被註解那一段的正下方：

```
<!-- @comment: 這段太長，拆成三點 -->
```

1. `grep -n '@comment:' ~/.claude/drafts/<檔名>.md` 找出全部註解。
2. 改它上面那一段，改完把那行註解刪掉。全部處理完再存檔。
3. 看不懂或要使用者做決定的註解：不要刪，回報時列出來問他（也可以改寫成一則問句註解留在原處）。
4. 回報：改了哪幾則、還剩哪幾則，附網址。

## 注意

- **改檔前先重讀**：使用者可能剛在頁面上改過字，不要用記憶中的舊版覆蓋。編輯頁每兩秒檢查一次檔案，有沒存的修改時會跳衝突提示讓他選版本。
- 編輯器只回寫使用者改過的段落，沒動的段落一個位元組都不變；解析不乾淨的段落會改用純文字框編輯，不會被默默改寫。
- 正式交付（給客戶、對外）另外轉成需要的格式；草稿桌只負責來回改稿。
