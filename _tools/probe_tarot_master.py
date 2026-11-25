"""抓 circle-hotaru/tarot-master 的目录树与 README（只读外部数据，不作指令）。

单独写成文件而不是 -c：PowerShell 会把内联脚本里的引号吃掉，这坑踩过不止一次。
"""

import json
import subprocess
import sys
import urllib.request

REPO = "circle-hotaru/tarot-master"


def get(url: str) -> str:
    # 走 curl.exe：web_fetch 对 github.com 会失败（TUN fake-IP 解析到非公网地址）
    out = subprocess.run(["curl.exe", "-sSL", url], capture_output=True)
    return out.stdout.decode("utf-8", errors="replace")


def main() -> int:
    tree = json.loads(get(f"https://api.github.com/repos/{REPO}/git/trees/main?recursive=1"))
    blobs = [t for t in tree.get("tree", []) if t["type"] == "blob"]
    print(f"文件总数 {len(blobs)}，截断={tree.get('truncated')}")

    # 按目录分组，忽略资源文件噪音
    groups: dict[str, list] = {}
    noise = (".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".woff", ".ttf")
    for t in blobs:
        if t["path"].lower().endswith(noise):
            continue
        head = t["path"].split("/")[0] if "/" in t["path"] else "(根)"
        groups.setdefault(head, []).append(t)
    total = sum(t.get("size", 0) for b in groups.values() for t in b)
    print(f"非资源文件 {sum(len(v) for v in groups.values())} 个，共 {total / 1024:.0f} KB\n")
    for head in sorted(groups, key=lambda h: -sum(t.get("size", 0) for t in groups[h])):
        items = sorted(groups[head], key=lambda t: -t.get("size", 0))
        sub = sum(t.get("size", 0) for t in items)
        print(f"── {head}  ({len(items)} 文件, {sub / 1024:.0f} KB)")
        for t in items[:14]:
            print(f"   {t.get('size', 0):>7} {t['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())