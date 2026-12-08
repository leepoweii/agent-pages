#!/usr/bin/env python3
"""draft-desk：一份草稿開一個臨時伺服器，在瀏覽器裡直接改字、留註解；按「送出」就結束，讓背景跑它的 agent 收到通知。

只用標準函式庫。由 start.py 啟動，設定走環境變數：
DRAFT_DESK_ROOT、DRAFT_DESK_DOC（草稿檔名，相對 ROOT）、DRAFT_DESK_PORT（0＝隨機）、DRAFT_DESK_BIND、
DRAFT_DESK_HOST（印出網址用）、DRAFT_DESK_TIMEOUT_HOURS、DRAFT_DESK_ALLOW。
退出碼：0 已送出；2 逾時。
"""

# LaunchAgent 用系統內建的 python3（3.9），不支援 `X | None` 型別語法
from __future__ import annotations

import ipaddress
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = Path(os.environ.get("DRAFT_DESK_ROOT", Path.home() / ".claude" / "drafts")).resolve()
PORT = int(os.environ.get("DRAFT_DESK_PORT", "0"))
DOC = os.environ.get("DRAFT_DESK_DOC", "")
# 只收 tailnet（Tailscale 的 CGNAT 網段）與本機；只綁 127.0.0.1 時外面本來就連不到。
ALLOW = [ipaddress.ip_network(c.strip()) for c in
         os.environ.get("DRAFT_DESK_ALLOW", "100.64.0.0/10,127.0.0.1/32,::1/128").split(",") if c.strip()]
DONE = threading.Event()
DIST = (Path(__file__).parent / "web" / "dist").resolve()
# 頁面上留註解、存檔的人；git commit 的作者也用這個名字，Claude 才分得出誰改的
AUTHOR = os.environ.get("DRAFT_DESK_AUTHOR", "使用者")
GIT_LOCK = threading.Lock()


# ---- git 自動存版 ----
# 草稿資料夾本身是一個 git repo。頁面存檔、外部改檔各自 commit，Claude 才能用 git diff／log 分出誰改了什麼。

def git(*args: str, check: bool = True) -> str:
    env = dict(os.environ, GIT_AUTHOR_EMAIL="draft-desk@localhost", GIT_COMMITTER_EMAIL="draft-desk@localhost",
               GIT_COMMITTER_NAME="draft-desk")
    # Windows 預設用 cp950 解碼子程式輸出，中文檔名、UTF-8 內容會解不開，git() 就拿到 None
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def git_init():
    if not (ROOT / ".git").exists():
        git("init", "-q")
    gi = ROOT / ".gitignore"
    if not gi.exists():
        # 只追蹤草稿；暫存檔與其他雜物不進版本
        gi.write_text("*\n!*/\n!*.md\n!.gitignore\n*.md.tmp\n", encoding="utf-8")
    commit_changes("初始匯入", ["."])


def commit_changes(source: str, paths: list[str]) -> bool:
    """把 paths 的變動 commit 起來；沒有變動就不 commit。呼叫端要持有 GIT_LOCK（或在啟動時單執行緒）。"""
    git("add", "-A", "--", *paths)
    changed = git("diff", "--cached", "--name-only", "-z").split("\0")
    changed = [c for c in changed if c]
    if not changed:
        return False
    names = "、".join(changed[:5]) + ("…" if len(changed) > 5 else "")
    git("commit", "-q", "--author", f"{source} <draft-desk@localhost>", "-m", f"{source}：{names}")
    return True


def watch_external():
    # Claude 用 Edit 直接改檔不會經過伺服器；定時把這類變動收成「外部修改」
    while True:
        time.sleep(2)
        try:
            with GIT_LOCK:
                if git("status", "--porcelain").strip():
                    commit_changes("外部修改", ["."])
        except Exception as e:  # 單次失敗不要讓監看執行緒死掉
            sys.stderr.write(f"watch_external: {e}\n")


def resolve(name: str) -> Path | None:
    # 名稱來自網址，必須擋掉 ../ 跳出草稿資料夾；一個伺服器只開這次指定的那份草稿
    p = (ROOT / name).resolve()
    if p.suffix != ".md" or ROOT not in p.parents:
        return None
    if DOC and p != (ROOT / DOC).resolve():
        return None
    return p


def mtime(p: Path) -> str:
    # 奈秒時間戳超過 JS 安全整數（2^53），用數字傳到瀏覽器會被捨入、回傳時永遠對不上，所以用字串
    return str(p.stat().st_mtime_ns)



class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: str | bytes, ctype: str = "text/html; charset=utf-8"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _allowed(self) -> bool:
        try:
            ip = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            ip = None
        if ip and any(ip in net for net in ALLOW):
            return True
        self._send(403, "forbidden")
        return False

    def do_GET(self):
        if not self._allowed():
            return
        u = urlparse(self.path)
        if u.path == "/" and DOC:
            self.send_response(302)
            self.send_header("Location", "/d/" + quote(DOC))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if u.path.startswith("/d/"):
            if not resolve(unquote(u.path[3:])):
                return self._send(404, "not found")
            # 檔名由前端從網址讀，這裡只回打包好的 SPA，順便把作者名字帶給前端
            page = (DIST / "index.html").read_text(encoding="utf-8")
            inject = "<script>window.DRAFT_DESK_AUTHOR=" + json.dumps(AUTHOR, ensure_ascii=False) + "</script></head>"
            return self._send(200, page.replace("</head>", inject, 1))
        if u.path == "/favicon.ico":
            # 瀏覽器會自動要圖示；回 404 會在主控台留一筆錯誤
            self.send_response(204)
            self.end_headers()
            return
        if u.path == "/powei.css":
            return self._static("powei.css")
        if u.path.startswith("/assets/"):
            return self._static(u.path[1:])
        if u.path == "/api/doc":
            p = resolve(parse_qs(u.query).get("name", [""])[0])
            if not p or not p.exists():
                return self._json(404, {"error": "not found"})
            return self._json(200, {"text": p.read_text(encoding="utf-8"), "mtime": mtime(p)})
        self._send(404, "not found")

    def do_POST(self):
        if not self._allowed():
            return
        if urlparse(self.path).path != "/api/submit":
            return self._send(404, "not found")
        with GIT_LOCK:
            # 送出前把還沒收的外部修改也記下來，agent 看 git log 才完整
            commit_changes("外部修改", ["."])
        # 先把回應送完再通知主執行緒結束，否則頁面可能收不到「已送出」
        self._json(200, {"ok": True})
        self.wfile.flush()
        DONE.set()

    def do_PUT(self):
        if not self._allowed():
            return
        u = urlparse(self.path)
        if u.path != "/api/doc":
            return self._send(404, "not found")
        p = resolve(parse_qs(u.query).get("name", [""])[0])
        if not p or not p.exists():
            return self._json(404, {"error": "not found"})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        # agent 和人可能同時改同一份檔；mtime 不符就拒絕，避免默默蓋掉對方的修改
        if body.get("base_mtime") != mtime(p) and not body.get("force"):
            return self._json(409, {"error": "conflict", "mtime": mtime(p)})
        rel = p.relative_to(ROOT).as_posix()
        with GIT_LOCK:
            # 先把存檔前就有的外部變動收掉，這次的 commit 才只含使用者在頁面上的修改
            commit_changes("外部修改", [rel])
            tmp = p.with_suffix(".md.tmp")
            tmp.write_text(body["text"], encoding="utf-8")
            tmp.replace(p)
            try:
                commit_changes(f"{AUTHOR}（頁面）", [rel])
            except Exception as e:
                sys.stderr.write(f"commit failed: {e}\n")
        self._json(200, {"mtime": mtime(p)})

    def _static(self, rel: str):
        f = (DIST / rel).resolve()
        if DIST not in f.parents or not f.is_file():
            return self._send(404, "not found（前端還沒打包？到 web/ 跑 pnpm build）")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    git_init()
    threading.Thread(target=watch_external, daemon=True).start()
    bind = os.environ.get("DRAFT_DESK_BIND", "127.0.0.1")
    host = os.environ.get("DRAFT_DESK_HOST", "127.0.0.1")
    hours = float(os.environ.get("DRAFT_DESK_TIMEOUT_HOURS", "24"))
    srv = ThreadingHTTPServer((bind, PORT), Handler)
    srv.daemon_threads = True
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    path = "/d/" + quote(DOC) if DOC else "/"
    print(f"草稿：http://{host}:{port}{path}", flush=True)
    print(f"本機：http://127.0.0.1:{port}{path}", flush=True)
    print(f"按「送出」後這個程序會結束（PID {os.getpid()}）", flush=True)
    submitted = DONE.wait(timeout=hours * 3600)
    srv.shutdown()
    srv.server_close()
    if submitted:
        print(f"已送出：{(ROOT / DOC).resolve() if DOC else ROOT}", flush=True)
        return 0
    with GIT_LOCK:
        commit_changes("外部修改", ["."])
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    print(f"逾時：{hours} 小時內沒有送出（{now}）；改過的字都已存檔", file=sys.stderr, flush=True)
    return 2


if __name__ == "__main__":
    sys.exit(main())
