# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""問題頁伺服器：送出一次就寫答案檔並結束，讓背景跑它的 agent 收到結束通知。

uv run serve.py questions.json --out <資料夾> [--port 0] [--host <名稱>] [--timeout-hours 24]
退出碼：0 已送出；2 逾時（寫 timeout 檔）；1 參數或題目錯誤。
"""
import argparse
import ipaddress
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "template.html"
# 頁面只用 powei.css 的變數與元件，沒有內建顏色；css 與 js 要同一版，所以先用 skill 自帶的 assets/。
SHOWME_DIRS = [HERE.parent / "assets"]
if os.environ.get("SHOWME_ROOT"):
    SHOWME_DIRS.append(Path(os.environ["SHOWME_ROOT"]))


def showme_asset(name):
    for d in SHOWME_DIRS:
        if (d / name).exists():
            return (d / name).read_bytes()
    print(f"警告：找不到 {name}（找過 {', '.join(map(str, SHOWME_DIRS))}），頁面會沒有樣式", file=sys.stderr)
    return b""

# 預設只收 tailnet（Tailscale 的 CGNAT 網段）與本機；ASK_PAGE_ALLOW 可改成以逗號分隔的 CIDR。
ALLOW = [ipaddress.ip_network(c.strip()) for c in
         os.environ.get("ASK_PAGE_ALLOW", "100.64.0.0/10,127.0.0.1/32,::1/128").split(",") if c.strip()]
OTHER = "其他"
MAX_BODY = 1_000_000


def die(msg):
    print(f"錯誤：{msg}", file=sys.stderr)
    sys.exit(1)


def load_questions(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        die(f"讀不到題目 {path}：{e}")
    for k in ("id", "title", "sections"):
        if k not in data:
            die(f"題目缺少 {k}")
    seen = set()
    for sec in data["sections"]:
        for q in sec.get("questions", []):
            key = q.get("key")
            if not key or key in seen or key == "note":
                die(f"題目 key 缺少、重複或用了保留字 note：{key!r}")
            seen.add(key)
            if not q.get("options"):
                die(f"{key} 沒有選項")
            rec = q.get("recommended", 0)
            if not 0 <= rec < len(q["options"]):
                die(f"{key} 的 recommended 超出選項範圍")
    return data


def tailnet_name(override):
    if override:
        return override
    if os.environ.get("ASK_PAGE_HOST"):
        return os.environ["ASK_PAGE_HOST"]
    if os.environ.get("AGENT_PAGES_TAILNET") == "0":
        return "127.0.0.1"
    try:
        out = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=5)
        st = json.loads(out.stdout)
        # 裝了但沒連線（Stopped、NeedsLogin）時 DNSName 還在，照用會給一個打不開的網址。
        if st.get("BackendState") == "Running":
            name = st["Self"]["DNSName"].rstrip(".")
            if name:
                return name
    except Exception:
        pass
    return "127.0.0.1"


def build(data, answers, note, comments=None):
    """以伺服器端的題目為準重算「改了哪些」，不信任頁面傳來的判斷。"""
    comments = comments or {}
    flat = [(q, q["options"][q.get("recommended", 0)]) for s in data["sections"] for q in s["questions"]]
    result, changed, lines_changed, lines_commented, lines_same = {}, [], [], [], []
    kept_comments = {}
    for q, rec in flat:
        key = q["key"]
        val = answers.get(key)
        if val not in q["options"] and val != OTHER:
            val = rec
        result[key] = val
        is_changed = val != rec
        line = f"[{key}] {q['text']} → {val}{'（改）' if is_changed else ''}"
        c = str(comments.get(key) or "").strip()
        if c:
            kept_comments[key] = c
            line += "\n    ↳ 補充：" + c.replace("\n", "\n      ")
        if is_changed:
            changed.append(key)
            lines_changed.append(line)
        elif c:
            lines_commented.append(line)
        else:
            lines_same.append(line)
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    obj = {"id": data["id"], "title": data["title"], "answers": result, "changed": changed,
           "comments": kept_comments, "note": note, "submitted_at": now}
    lines = [f"{data['title']}答案（{data['id']}）", f"改了 {len(changed)} 題，補充 {len(kept_comments)} 題", *lines_changed, *lines_commented, *lines_same]
    if note:
        lines.append(f"補充：{note}")
    return obj, "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description="問題頁：送出後寫答案檔並結束")
    ap.add_argument("questions")
    ap.add_argument("--out", required=True, help="答案檔寫到這個資料夾")
    ap.add_argument("--port", type=int, default=int(os.environ.get("ASK_PAGE_PORT", "0")), help="0＝隨機（環境變數 ASK_PAGE_PORT）")
    ap.add_argument("--host", help="印出網址用的主機名（環境變數 ASK_PAGE_HOST；預設取 tailscale 的 DNSName，沒有就 127.0.0.1）")
    ap.add_argument("--bind", default=os.environ.get("ASK_PAGE_BIND"), help="監聽位址（環境變數 ASK_PAGE_BIND；預設：網址是 tailnet 就 0.0.0.0，否則 127.0.0.1）")
    ap.add_argument("--timeout-hours", type=float, default=24)
    args = ap.parse_args()

    data = load_questions(args.questions)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # 先清掉上一輪的結果，避免 agent 讀到舊答案。
    for f in ("answers.json", "answers.txt", "timeout"):
        (out / f).unlink(missing_ok=True)

    # 題目 JSON 塞進 <script>，要擋掉 </script> 提早結束。
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = TEMPLATE.read_text(encoding="utf-8").replace("/*__QUESTIONS__*/null", payload).encode()
    assets = {"/powei.css": (showme_asset("powei.css"), "text/css"),
              "/powei.js": (showme_asset("powei.js"), "text/javascript")}
    done = threading.Event()
    lock = threading.Lock()
    claimed = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            sys.stderr.write(f"[ask-page] {self.client_address[0]} {fmt % a}\n")

        def allowed(self):
            try:
                ip = ipaddress.ip_address(self.client_address[0])
            except ValueError:
                return False
            if any(ip in net for net in ALLOW):
                return True
            self.send(403, b"forbidden\n", "text/plain")
            return False

        def send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.allowed():
                return
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                self.send(200, page, "text/html")
            elif path in assets:
                self.send(200, *assets[path])
            else:
                self.send(404, b"not found\n", "text/plain")

        def do_POST(self):
            if not self.allowed():
                return
            if self.path.split("?")[0] != "/submit":
                return self.send(404, b"not found\n", "text/plain")
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > MAX_BODY:
                    raise ValueError("too large")
                body = json.loads(self.rfile.read(n) or b"{}")
                answers = body.get("answers") or {}
                note = str(body.get("note") or "").strip()
                comments = body.get("comments") or {}
                if not isinstance(comments, dict):
                    raise ValueError("comments")
                if not isinstance(answers, dict):
                    raise ValueError("answers")
            except Exception:
                return self.send(400, b'{"ok":false}', "application/json")
            with lock:
                if claimed:
                    return self.send(409, b'{"ok":false,"error":"already submitted"}', "application/json")
                obj, text = build(data, answers, note, comments)
                (out / "answers.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                (out / "answers.txt").write_text(text, encoding="utf-8")
                claimed.append(True)
            # 先把回應送完再通知主執行緒結束，否則程序可能在頁面收到「已送出」前就退出。
            self.send(200, json.dumps({"ok": True, "message": "已送出，可以關掉這頁"}, ensure_ascii=False).encode(), "application/json")
            self.wfile.flush()
            done.set()

    host = tailnet_name(args.host)
    # 沒有 tailnet 時不對外開埠：公司 Wi-Fi 上的其他電腦不該連得到。
    bind = args.bind or ("127.0.0.1" if host in ("127.0.0.1", "localhost") else "0.0.0.0")
    srv = ThreadingHTTPServer((bind, args.port), Handler)
    srv.daemon_threads = True
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"問題頁：http://{host}:{port}/", flush=True)
    print(f"本機：http://127.0.0.1:{port}/", flush=True)
    print(f"答案會寫到：{out.resolve()}/answers.txt（PID {os.getpid()}）", flush=True)

    submitted = done.wait(timeout=args.timeout_hours * 3600)
    srv.shutdown()
    srv.server_close()
    if submitted:
        print(f"已送出：{(out / 'answers.txt').resolve()}", flush=True)
        sys.exit(0)
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    (out / "timeout").write_text(f"{args.timeout_hours} 小時內沒有送出（{now}）\n", encoding="utf-8")
    print(f"逾時：{args.timeout_hours} 小時內沒有送出", file=sys.stderr, flush=True)
    sys.exit(2)


if __name__ == "__main__":
    main()
