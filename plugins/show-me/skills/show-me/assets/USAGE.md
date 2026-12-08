# show-me 頁面樣式規則（給 agent）

- 開頭固定三行：
  ```html
  <html lang="zh-Hant" data-theme="auto">
  <link rel="stylesheet" href="/powei.css">
  <script src="/powei.js" defer></script>   <!-- 要右上角深淺色切換才加 -->
  ```
  `data-theme="auto"` 代表這頁支援深色，會跟系統切換；沒寫就固定淺色（舊頁靠這個不壞）。
- **只用變數與 `pw-` 元件**：顏色一律 `var(--ink)`、`var(--bg)`、`var(--surface)`、`var(--line)`、`var(--pink)`、`var(--good|warn|bad|info)` 與各自的 `-wash`。不寫 `#fff`、`#1f3b5a`、`white` 這類固定顏色；寫死的顏色在深色下會白底白字。
- 間距用 `var(--s1)`～`var(--s12)`（4px 節奏）；圓角用 `var(--radius)`／`var(--radius-sm)`。
- 元件從 `gallery.html` 挑，每個都有「什麼時候用」。常用：`pw-note`、`pw-table`（外包 `pw-table-wrap`）、`pw-stat`、`pw-dot`、`pw-btn`、`pw-steps`、`pw-figure`、問題頁的 `pw-q`／`pw-choices`／`pw-bar`。
- 自己的 class 不要用 `pw-` 開頭。
- 一頁最多一個粉紅主按鈕（`pw-btn primary`）；粉紅只當品牌 accent，其他都用灰階。
- 手機寬度要能看：不要固定寬度，表格包 `pw-table-wrap`，用 Playwright 開 390px 寬截一張確認沒有橫向捲動。
- 交出前用 Playwright 的 `colorScheme: 'dark'` 再截一張，確認深色下沒有看不見的字。
- 局部要深色（例如展示區）可在區塊上加 `data-theme="dark"`。
