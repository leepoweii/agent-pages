# show-me 的來源與授權

- 上游：HumanLayer 的 skills repo，`plugins/show-me/skills/show-me/SKILL.md`
  - https://github.com/humanlayer/skills/tree/main/plugins/show-me
  - 取用版本：2026-08-22 安裝時的版本（上游最近一次修改 show-me 的 commit 為 `bba9d13`，2026-09-12）
- 授權：MIT License，Copyright (c) 2026 HumanLayer。全文在同資料夾的 `LICENSE-humanlayer`，依授權要求隨附。

## 和上游的差別

上游的 SKILL.md 從開頭到「For a visual UI … support desktop and mobile.」那段原樣保留，只改了三處：

1. 拿掉 frontmatter 的 `disable-model-invocation: true`，讓 agent 能自己判斷何時用。
2. 上游寫完 HTML 後直接 `open` 本機檔案；這裡改成「發布」步驟：先清 30 天前的舊頁、起本機靜態伺服器、組網址、`curl` 驗證打得開才交給使用者。
3. 新增 `scripts/showme.sh`（發布小工具）、`assets/`（共用樣式表 `powei.css`、`powei.js`，元件目錄 `gallery.html`、規則 `USAGE.md`）與 `examples/`。這些檔案是本 repo 作者寫的，以本 repo 的 MIT 授權釋出。
