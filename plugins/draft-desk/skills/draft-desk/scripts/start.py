#!/usr/bin/env python3
"""開一份草稿的編輯頁：在前景跑到使用者按「送出」（退出碼 0）或逾時（退出碼 2）。macOS／Linux／Windows 共用。

用法：python3 start.py <草稿檔名.md> [--timeout-hours 24]
agent 要用背景執行（Claude Code：Bash 的 run_in_background），程序結束時就會收到通知。

用 Python 而不是 bash：Windows 上 `bash` 常是 WSL 啟動器、`python3` 是商店空殼，bash 腳本跑不起來。
不做 launchd／systemd 常駐：macOS 上 launchd 起的 python 讀不到 ~/Documents 這類受保護資料夾
（全域 git hook 常在那，commit 會失敗）；從 agent 的對話裡啟動，伺服器繼承對話的權限。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE / "app"
SKILL = HERE.parent.name


def find_config() -> Path | None:
    # 發現順序：環境變數 DRAFT_DESK_CONFIG → ~/.config/draft-desk/config.json → skill 資料夾的 config.local.json
    env = os.environ.get("DRAFT_DESK_CONFIG")
    if env and Path(env).is_file():
        return Path(env)
    xdg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / SKILL / "config.json"
    if xdg.is_file():
        return xdg
    cand = HERE.parent / "config.local.json"
    return cand if cand.is_file() else None


def tailnet_host() -> str:
    # 每台機器自己問 Tailscale，網址不存進會同步到多台的設定檔
    exe = shutil.which("tailscale")
    if not exe or os.environ.get("AGENT_PAGES_TAILNET", "1") == "0":
        return ""
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10).stdout
        st = json.loads(out)
        # 裝了但沒連線時 DNSName 還在，照用會給一個打不開的網址。
        if st.get("BackendState") != "Running":
            return ""
        return st["Self"]["DNSName"].rstrip(".")
    except Exception:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="開一份草稿的編輯頁，按送出後結束")
    ap.add_argument("doc", help="草稿檔名（相對草稿資料夾），例如 企劃.md")
    ap.add_argument("--timeout-hours", type=float, default=float(os.environ.get("DRAFT_DESK_TIMEOUT_HOURS", "24")))
    args = ap.parse_args()

    cfg_path = find_config()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path else {}
    author = os.environ.get("DRAFT_DESK_AUTHOR") or cfg.get("author_name") or "使用者"
    if "<" in author:
        print(f"ERR_PLACEHOLDER: {cfg_path} 的 author_name 還沒填", file=sys.stderr)
        return 1
    drafts = Path(os.environ.get("DRAFT_DESK_ROOT") or Path.home() / ".claude" / "drafts")
    if not (drafts / args.doc).is_file() or not args.doc.endswith(".md"):
        print(f"ERR_NO_DOC: 找不到草稿 {drafts / args.doc}（先把草稿寫進草稿資料夾）", file=sys.stderr)
        return 1

    if not (APP / "web" / "dist" / "index.html").is_file():
        # 打包產物本來就隨 plugin 附上；只有自己改了編輯頁原始碼、刪掉 dist 時才需要 Node＋pnpm
        pnpm = shutil.which("pnpm")
        if not pnpm:
            print("ERR_NO_DIST: 找不到打包好的編輯頁，重新打包需要 Node 22＋pnpm", file=sys.stderr)
            return 1
        for a in (["install", "--frozen-lockfile", "--ignore-scripts"], ["build"]):
            subprocess.run([pnpm, *a], cwd=APP / "web", check=True, stdout=subprocess.DEVNULL)

    host = tailnet_host()
    env = dict(os.environ, DRAFT_DESK_AUTHOR=author, DRAFT_DESK_ROOT=str(drafts), DRAFT_DESK_DOC=args.doc,
               DRAFT_DESK_PORT=os.environ.get("DRAFT_DESK_PORT", "0"),
               DRAFT_DESK_HOST=host or "127.0.0.1",
               # 沒有 tailnet 就只開給本機：公司 Wi-Fi 上的其他電腦不該連得到
               DRAFT_DESK_BIND=os.environ.get("DRAFT_DESK_BIND") or ("0.0.0.0" if host else "127.0.0.1"),
               DRAFT_DESK_TIMEOUT_HOURS=str(args.timeout_hours), PYTHONIOENCODING="utf-8")
    # 用子程序而不是 exec：Windows 的 os.exec* 會另起程序並讓這裡先結束，agent 會以為已經送出
    return subprocess.run([sys.executable, str(APP / "server.py")], env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
