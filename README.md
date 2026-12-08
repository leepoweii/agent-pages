# agent-pages

讓 coding agent（Claude Code、Codex 等）別只在終端機吐一大段字，而是把三種東西變成網頁：

| skill | 解決什麼 | 你會拿到 |
|---|---|---|
| **ask-page** | agent 一次要你做 3 個以上的決定 | 一個問題頁，手機點選、按送出，agent 直接讀答案檔 |
| **show-me** | agent 要讓你看懂一個結果或設計 | 虛擬碼、呼叫樹、Mermaid；講不清楚的寫成一頁 HTML，給你可開的網址 |
| **draft-desk** | agent 寫的文件草稿要你改 | 瀏覽器裡直接改字、留 `@comment`，agent 用 git 看你改了哪幾句 |

三支都只用 Python 標準函式庫起本機伺服器。沒有 Tailscale 就只開給本機；Tailscale 連線中時自動改給 tailnet 網址，手機也打得開。

- **要你回應的**（ask-page、draft-desk）：一次開一個臨時頁面，你按「送出」程序就結束，agent 收到通知直接接手。
- **只給你看的**（show-me）：伺服器常駐，舊連結 30 天內都打得開。

## 需求

- Python 3.10 以上、git、curl
- 選用：[uv](https://docs.astral.sh/uv/)（ask-page 的範例指令用 `uv run`，沒有就改 `python3`）
- 選用：[Tailscale](https://tailscale.com/)，要從手機或別台電腦開頁面才需要

## 安裝

### 方法一：Claude Code plugin marketplace

```text
/plugin marketplace add leepoweii/agent-pages
/plugin install ask-page@agent-pages
/plugin install show-me@agent-pages
/plugin install draft-desk@agent-pages
```

也可以先 `git clone` 下來，用本機路徑：`/plugin marketplace add ./agent-pages`。

### 方法二：直接複製 skill 資料夾

適用 Claude Code、Codex 或其他讀 `SKILL.md` 的 agent。

```bash
git clone https://github.com/leepoweii/agent-pages.git
cd agent-pages
mkdir -p ~/.claude/skills            # Codex 用 ~/.agents/skills
cp -R plugins/ask-page/skills/ask-page     ~/.claude/skills/
cp -R plugins/show-me/skills/show-me       ~/.claude/skills/
cp -R plugins/draft-desk/skills/draft-desk ~/.claude/skills/
```

裝好後重開 agent，跟它說「做成問題頁」「show me」「寫成草稿給我改」就會用到。

## 設定

沒有任何主機名、網域寫死在程式裡；全部是環境變數，不設就用預設值。

| skill | 變數 | 預設 | 說明 |
|---|---|---|---|
| ask-page | `ASK_PAGE_HOST` | Tailscale 連線中就用它的 DNS 名稱，否則 `127.0.0.1` | 給你的網址用哪個主機名 |
| ask-page | `ASK_PAGE_PORT` | `0`（隨機） | 監聽埠 |
| ask-page | `ASK_PAGE_BIND` | 網址是 tailnet 就 `0.0.0.0`，否則 `127.0.0.1` | 監聽位址 |
| ask-page | `ASK_PAGE_ALLOW` | `100.64.0.0/10,127.0.0.1/32,::1/128` | 允許連線的網段，其他回 403 |
| show-me | `SHOWME_ROOT` | `~/.local/share/showme` | 頁面資料夾 |
| show-me | `SHOWME_PORT` | `8770` | 本機埠 |
| show-me | `SHOWME_BIND` | `127.0.0.1` | 監聽位址 |
| show-me | `SHOWME_HTTPS_PORT` | `8453` | 自動 `tailscale serve` 用的 HTTPS 埠 |
| show-me | `SHOWME_BASE_URL` | 自動：tailnet 連線中用 `https://<名稱>:<SHOWME_HTTPS_PORT>`，否則 `http://127.0.0.1:<SHOWME_PORT>` | 給你的網址前綴，設了就照設定 |
| show-me | `SHOWME_KEEP_DAYS` | `30` | 舊頁面保留天數 |
| draft-desk | `DRAFT_DESK_AUTHOR` | 設定檔的 `author_name`，沒有就「使用者」 | 註解與存檔的作者名 |
| draft-desk | `DRAFT_DESK_ROOT` | `~/.claude/drafts` | 草稿資料夾（自動建成 git repo） |
| draft-desk | `DRAFT_DESK_PORT` | `0`（隨機） | 監聽埠 |
| draft-desk | `DRAFT_DESK_TIMEOUT_HOURS` | `24` | 沒按送出時多久自動結束 |
| draft-desk | `DRAFT_DESK_ALLOW` | `100.64.0.0/10,127.0.0.1/32,::1/128` | 允許連線的網段，其他回 403 |
| 三支共用 | `AGENT_PAGES_TAILNET` | `1` | 設 `0` 就不碰 Tailscale，只給本機網址 |

draft-desk 也可以用設定檔：`~/.config/draft-desk/config.json`，格式見 `config.example.json`。

### 手機打得開（Tailscale）

三支用同一個判斷：`tailscale status` 顯示連線中才用 tailnet，裝了但沒連線、沒裝、或設了 `AGENT_PAGES_TAILNET=0`，都只給本機網址。

- ask-page、draft-desk：連線中時監聽所有介面，但只收 tailnet 與本機的連線，其他回 403；網址用這台的 Tailscale 名稱。
- show-me：伺服器只綁本機，`showme.sh start` 自動跑 `tailscale serve --bg --https=<SHOWME_HTTPS_PORT>` 轉發。

## 試跑一次

```bash
# ask-page：起問題頁（背景），用 curl 代替手機送出答案
python3 ~/.claude/skills/ask-page/scripts/serve.py \
  ~/.claude/skills/ask-page/examples/questions.json --out /tmp/ask-demo --port 8811 &
curl -fsS -X POST http://127.0.0.1:8811/submit \
  -H 'Content-Type: application/json' -d '{"answers":{"inuse":"可以刪，內容改顯示預設圖"},"note":"試跑"}'
cat /tmp/ask-demo/answers.txt

# show-me：起伺服器、寫一頁、拿網址
bash ~/.claude/skills/show-me/scripts/showme.sh start
echo '<link rel="stylesheet" href="/powei.css"><div class="pw-wrap"><h1>Hello</h1></div>' \
  > "$(bash ~/.claude/skills/show-me/scripts/showme.sh dir)/show-me-hello.html"
curl -fsS "$(bash ~/.claude/skills/show-me/scripts/showme.sh url show-me-hello.html)" | head -1

# draft-desk：放一份草稿、開編輯頁（背景），用 curl 代替按「送出」
mkdir -p ~/.claude/drafts && printf '# 試寫\n\n第一段。\n' > ~/.claude/drafts/demo.md
DRAFT_DESK_PORT=8812 python3 ~/.claude/skills/draft-desk/scripts/start.py demo.md &
sleep 1
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8812/d/demo.md
curl -fsS -X POST http://127.0.0.1:8812/api/submit; wait $!; echo "退出碼 $?"
```

## 公開前掃描

`scripts/scan.py` 掃密鑰、token、`*.ts.net`、tailnet IP、電子郵件、家目錄路徑，以及你自己的封鎖詞（主機名、客戶名）。封鎖詞檔本身就含敏感字，放在 repo 外：

```bash
python3 scripts/scan.py --words ~/.config/agent-pages/deid-words.txt
```

## 授權與出處

- 本 repo 以 MIT 授權釋出，見 `LICENSE`。
- **show-me** 改寫自 [HumanLayer 的 show-me skill](https://github.com/humanlayer/skills/tree/main/plugins/show-me)（MIT，Copyright (c) 2026 HumanLayer）。上游原文保留，加上了發布步驟、`showme.sh` 與共用樣式表；差異與上游授權全文見 `plugins/show-me/NOTICE.md`、`plugins/show-me/LICENSE-humanlayer`。
- draft-desk 的編輯頁用到 [Tiptap](https://tiptap.dev/)、React、Vite，打包好的 `web/dist` 隨附，執行時不需要 Node。
