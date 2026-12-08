#!/usr/bin/env python3
"""公開前掃描：密鑰、token、tailnet 網域與 IP、個人信箱、家目錄路徑，以及你自己的封鎖詞。

用法：python3 scripts/scan.py [--words <封鎖詞檔>]
- 封鎖詞檔一行一個字串（# 開頭是註解），放主機名、客戶名這類「不能寫進 repo 的字」。
  這個檔本身就含敏感字，所以放在 repo 外（預設 ~/.config/agent-pages/deid-words.txt，或環境變數 DEID_WORDS）。
- 掃 git 追蹤的檔案加上還沒追蹤、沒被 .gitignore 的檔案。
- 有命中就印出「檔案:行號: 類別: 片段」並以退出碼 1 結束；乾淨就印 OK、退出碼 0。
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILTIN = [
    (r"gh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"sk-[A-Za-z0-9_-]{20,}", "API key (sk-)"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"xox[baprs]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"AIza[0-9A-Za-z_-]{30,}", "Google API key"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"(?i)(api[_-]?key|secret|password|passwd|access[_-]?token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}", "inline secret"),
    (r"[A-Za-z0-9-]+\.ts\.net", "tailnet 網域 *.ts.net"),
    (r"\btail[0-9a-f]{6}\b", "tailnet 名稱"),
    (r"\b100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.\d{1,3}\.\d{1,3}\b", "tailnet IP"),
    (r"/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+", "家目錄路徑"),
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", "電子郵件"),
]
# 確定是範例或工具自己用的字串，命中也放行。
ALLOW = ["draft-desk@localhost", "/Users/foo", "/home/user", "100.64.0.0/10"]
# 打包好的前端程式碼（第三方函式庫）會有一大堆 email 樣式的字串；這類檔只掃密鑰與網域，不掃 email。
BUNDLE = re.compile(r"web/dist/assets/.*\.js$|pnpm-lock\.yaml$")


def files():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"],
                         capture_output=True, text=True, check=True).stdout
    return [ROOT / f for f in out.splitlines() if f]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", default=os.environ.get("DEID_WORDS",
                    str(Path.home() / ".config/agent-pages/deid-words.txt")))
    args = ap.parse_args()
    pats = [(re.compile(p), d) for p, d in BUILTIN]
    wf = Path(args.words)
    nwords = 0
    if wf.is_file():
        for w in wf.read_text(encoding="utf-8").splitlines():
            w = w.strip()
            if w and not w.startswith("#"):
                pats.append((re.compile(re.escape(w), re.I), "封鎖詞"))
                nwords += 1
    else:
        print(f"提醒：沒有封鎖詞檔 {wf}，只掃內建規則", file=sys.stderr)
    hits = 0
    fs = files()
    for f in fs:
        rel = f.relative_to(ROOT).as_posix()
        if rel == "scripts/scan.py" or not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for rx, desc in pats:
                if desc == "電子郵件" and BUNDLE.search(rel):
                    continue
                for m in rx.finditer(line):
                    s = m.group(0)
                    if any(s in a and a in line for a in ALLOW):
                        continue
                    hits += 1
                    print(f"{rel}:{n}: {desc}: {s[:60]}")
    print(f"掃了 {len(fs)} 個檔案、內建規則 {len(BUILTIN)} 條、封鎖詞 {nwords} 個：", end="")
    print("OK，沒有命中" if not hits else f"命中 {hits} 處")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
