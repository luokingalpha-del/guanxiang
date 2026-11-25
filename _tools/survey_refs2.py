"""第二轮：补齐星数/活跃度（用 core API，额度有限，只查清单里点名的），
并把最相关的几个仓库 README 抓下来。"""

from __future__ import annotations

import json
import os
import time
import urllib.request

OUT = r"D:\DeepSeek\紫薇斗数\_tools\ref_survey"
HEADERS = {"User-Agent": "dsh-survey", "Accept": "application/vnd.github+json"}

# 清单点名但没有元数据的（search 没覆盖到）
REPOS = [
    "SylarLong/iztro",
    "6tail/lunar-python",
    "china-testing/bazi",
    "daman-ovo-0404/tarot-skill",
    "katelouie/arcanite",
    "baifengxi/TarotOracle",
    "Ivapol2005/tarotAI",
    "OlegChe77/star-passport",
    "xiongdun8/liuyao",
    "0xfnzero/YiSphere",
    "eamanc-lab/fortune-telling-skills",
    "ChenJiangxi/BaziQA",
    "weizeW/mingli-skills",
    "dglijin-oss/chinese-metaphysics-skills",
    "jinchenma94/bazi-skill",
    "ChiShengChen/bazaar-of-fates",
    "hhszzzz/taibu",
    "FANzR-arch/Numerologist_skills",
]

# 值得细读的 README（其余只看许可证）
READ_READMES = ["ChiShengChen/bazaar-of-fates", "hhszzzz/taibu",
                "katelouie/arcanite", "FANzR-arch/Numerologist_skills",
                "weizeW/mingli-skills", "dglijin-oss/chinese-metaphysics-skills",
                "jinchenma94/bazi-skill"]


def api(url: str):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"_error": str(exc)}


def raw(repo: str, names: list[str]):
    for branch in ("main", "master"):
        for name in names:
            url = f"https://raw.githubusercontent.com/{repo}/{branch}/{name}"
            req = urllib.request.Request(url, headers={"User-Agent": "dsh-survey"})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return name, resp.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                continue
    return None, None


def main() -> None:
    out = {}
    for repo in REPOS:
        info = api(f"https://api.github.com/repos/{repo}")
        if "_error" in info:
            print(f"{repo:<46} 取不到：{info['_error']}")
            out[repo] = {"error": info["_error"]}
            continue
        row = {
            "stars": info["stargazers_count"],
            "licence": (info.get("license") or {}).get("spdx_id"),
            "pushed": info["pushed_at"][:10],
            "language": info.get("language"),
            "size_kb": info.get("size"),
            "archived": info.get("archived"),
            "desc": (info.get("description") or "")[:150],
            "topics": (info.get("topics") or [])[:8],
        }
        out[repo] = row
        print(f"{repo:<46} ★{row['stars']:<6} {str(row['licence']):<12} "
              f"{row['pushed']} {row['language']}")
        if repo in READ_READMES:
            name, text = raw(repo, ["README.md", "readme.md", "README_EN.md"])
            if text:
                path = os.path.join(OUT, repo.replace("/", "__") + "__README.md")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
                print(f"    ↳ {name} {len(text)} 字符")
        time.sleep(1)

    dst = os.path.join(OUT, "_repos.json")
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"\n落盘 {dst}")


if __name__ == "__main__":
    main()