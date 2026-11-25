"""看两个真正相关的仓库里到底有什么数据。

- look-fate/tarot-lab        MIT，44MB，牌义 + 20 多种牌阵 + 牌面图
- daman-ovo-0404/tarot-skill MIT，★485，78 牌牌义 + 牌间关系理论（我们只用了它的 draw.py）

只读。raw.githubusercontent.com 不计入 API 限流，所以内容一律走 raw 取。
"""

import json
import subprocess
import sys

RAW = "https://raw.githubusercontent.com/{repo}/main/{path}"


def curl(url: str) -> str:
    out = subprocess.run(["curl.exe", "-sSL", url], capture_output=True)
    return out.stdout.decode("utf-8", errors="replace")


def tree(repo: str) -> list[dict]:
    data = json.loads(curl(f"https://api.github.com/repos/{repo}/git/trees/main?recursive=1"))
    if "tree" not in data:
        print(f"  ⚠️ {repo}: {json.dumps(data, ensure_ascii=False)[:160]}")
        return []
    return [t for t in data["tree"] if t["type"] == "blob"]


def summarize(repo: str, limit: int = 18) -> None:
    blobs = tree(repo)
    if not blobs:
        return
    total = sum(b.get("size", 0) for b in blobs)
    print("=" * 78)
    print(f"{repo}  {len(blobs)} 文件  {total / 1024:.0f} KB")
    # 数据文件优先
    priority = [b for b in blobs
                if b["path"].lower().endswith((".json", ".md", ".csv", ".ts", ".py", ".yaml", ".yml"))]
    for b in sorted(priority, key=lambda x: -x.get("size", 0))[:limit]:
        print(f"  {b.get('size', 0):>8} {b['path']}")
    images = [b for b in blobs if b["path"].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
    print(f"  图片 {len(images)} 张，样例：{[b['path'] for b in images[:3]]}")


def head(path: str, repo: str, chars: int = 1200) -> None:
    text = curl(RAW.format(repo=repo, path=path))
    print("=" * 78)
    print(f"### {repo}/{path}  ({len(text)} 字符)")
    print(text[:chars])


def main() -> int:
    summarize("look-fate/tarot-lab")
    summarize("daman-ovo-0404/tarot-skill")
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else ""
    if target == "head":
        head(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1200)
    else:
        sys.exit(main())