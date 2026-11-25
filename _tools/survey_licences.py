"""逐个确认许可证文件到底存不存在（GitHub 的 NOASSERTION 不等于无证，也不等于有证）。"""

from __future__ import annotations

import os
import urllib.request

REPOS = [
    "hhszzzz/taibu",
    "ChiShengChen/bazaar-of-fates",
    "china-testing/bazi",
    "weizeW/mingli-skills",
    "dglijin-oss/chinese-metaphysics-skills",
    "FANzR-arch/Numerologist_skills",
    "eamanc-lab/fortune-telling-skills",
    "jinchenma94/bazi-skill",
    "baifengxi/TarotOracle",
    "OlegChe77/star-passport",
    "Ivapol2005/tarotAI",
    "0xfnzero/YiSphere",
    "jlankellii/star-mcp",
    "SylarLong/iztro",
    "6tail/lunar-python",
]
NAMES = ["LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "LICENCE", "LICENSE-MIT"]


def try_raw(repo: str, branch: str, name: str) -> str | None:
    url = f"https://raw.githubusercontent.com/{repo}/{branch}/{name}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "dsh-survey"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    out = {}
    for repo in REPOS:
        hit = None
        for branch in ("main", "master"):
            for name in NAMES:
                text = try_raw(repo, branch, name)
                if text:
                    hit = (name, text)
                    break
            if hit:
                break
        if not hit:
            print(f"{repo:<46} ❌ 无许可证文件")
            out[repo] = None
            continue
        name, text = hit
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        headline = " / ".join(lines[:2])[:110]
        kind = "?"
        low = text.lower()
        if "polyform noncommercial" in low:
            kind = "PolyForm-NC"
        elif "gnu affero" in low:
            kind = "AGPL"
        elif "gnu general public" in low:
            kind = "GPL"
        elif "apache license" in low:
            kind = "Apache-2.0"
        elif "mit license" in low or ("permission is hereby granted" in low and "mit" in low):
            kind = "MIT"
        elif "creative commons" in low:
            kind = "CC"
        elif "bsd" in low:
            kind = "BSD"
        print(f"{repo:<46} {name:<12} → {kind:<12} {headline[:70]}")
        out[repo] = {"file": name, "kind": kind, "head": headline}
        # 不落盘第三方 LICENSE 全文：只留判定结果，避免把别人的文本搬进本仓库

    import json
    with open(os.path.join(r"D:\DeepSeek\紫薇斗数\_tools\ref_survey", "_licences.json"),
              "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()