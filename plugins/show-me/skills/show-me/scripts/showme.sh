#!/usr/bin/env bash
# show-me 發布小工具：start（沒在跑就起本機靜態伺服器）、url <檔名>、prune、dir。
# 設定全走環境變數，沒有寫死任何主機名：
#   SHOWME_ROOT       頁面資料夾（預設 ~/.local/share/showme）
#   SHOWME_PORT       本機埠（預設 8770）
#   SHOWME_BIND       監聽位址（預設 127.0.0.1；tailnet 由 tailscale serve 代理，不必對外開）
#   SHOWME_HTTPS_PORT tailscale serve 對外的 HTTPS 埠（預設 8453）
#   SHOWME_BASE_URL   給人的網址前綴；沒設就自動判斷：Tailscale 連線中用 https://<這台的 tailnet 名稱>:<HTTPS 埠>，否則 http://127.0.0.1:<埠>
#   AGENT_PAGES_TAILNET=0  不碰 Tailscale，只給本機網址
#   SHOWME_KEEP_DAYS  prune 保留天數（預設 30）
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DOC="${SHOWME_ROOT:-$HOME/.local/share/showme}"
PORT="${SHOWME_PORT:-8770}"
BIND="${SHOWME_BIND:-127.0.0.1}"
HTTPS="${SHOWME_HTTPS_PORT:-8453}"
LOCAL="http://127.0.0.1:$PORT"

# Tailscale 連線中才回傳這台的 tailnet 名稱；裝了但沒連線時 DNSName 還在，照用會給打不開的網址
tailnet_name() {
  [ "${AGENT_PAGES_TAILNET:-1}" = 0 ] && return 0
  command -v tailscale >/dev/null 2>&1 || return 0
  tailscale status --json 2>/dev/null | python3 -c 'import json,sys
try:
    d=json.load(sys.stdin)
    if d.get("BackendState")=="Running": print(d["Self"]["DNSName"].rstrip("."))
except Exception: pass' 2>/dev/null || true
}
served() { tailscale serve status 2>/dev/null | grep -q ":$HTTPS"; }

base_url() {
  if [ -n "${SHOWME_BASE_URL:-}" ]; then echo "${SHOWME_BASE_URL%/}"; return; fi
  local name; name="$(tailnet_name)"
  if [ -n "$name" ] && served; then echo "https://$name:$HTTPS"; else echo "$LOCAL"; fi
}

# 沒設 SHOWME_BASE_URL、Tailscale 連線中、這個 HTTPS 埠還沒轉發時，自動接上；失敗就只給本機網址
ensure_tailnet() {
  [ -n "${SHOWME_BASE_URL:-}" ] && return 0
  [ -n "$(tailnet_name)" ] || return 0
  served && return 0
  tailscale serve --bg --https="$HTTPS" "$LOCAL" >/dev/null 2>&1 || echo "接 tailnet 失敗，只給本機網址" >&2
}

up() { curl -fs -o /dev/null --max-time 2 "http://127.0.0.1:$PORT/powei.css"; }

case "${1:-}" in
  dir) mkdir -p "$DOC"; echo "$DOC" ;;
  start)
    mkdir -p "$DOC"
    # 共用樣式表每次都覆蓋成 skill 自帶的版本，css 與 js 才會同一版。
    cp -f "$HERE/assets/powei.css" "$HERE/assets/powei.js" "$DOC/"
    if up; then ensure_tailnet; echo "show-me 已在跑：$(base_url)/"; exit 0; fi
    # 不做 launchd 常駐：macOS 上 launchd 起的程序讀不到 ~/Documents 這類受保護資料夾；從對話裡起，伺服器繼承對話的權限。
    nohup python3 -m http.server "$PORT" --bind "$BIND" --directory "$DOC" >>"$DOC/.server.log" 2>&1 &
    for _ in $(seq 1 20); do up && { ensure_tailnet; echo "show-me：$(base_url)/（PID $!）"; exit 0; }; sleep 0.25; done
    echo "ERR_START: 伺服器沒起來，看 $DOC/.server.log" >&2; exit 1 ;;
  url)
    [ -n "${2:-}" ] || { echo "用法：showme.sh url <檔名>" >&2; exit 1; }
    echo "$(base_url)/$2" ;;
  prune)
    find "$DOC" -maxdepth 1 -mtime +"${SHOWME_KEEP_DAYS:-30}" -type f \
      \( -name "*.html" -o -name "*.png" -o -name "*.mp4" -o -name "*.webm" \) \
      ! -name "index.html" ! -name "*.css" -print -delete ;;
  *) echo "用法：showme.sh start | url <檔名> | prune | dir" >&2; exit 1 ;;
esac
