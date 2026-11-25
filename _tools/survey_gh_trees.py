"""补充核实：这几个仓库到底有没有"计算引擎"，还是只有提示词。

判断依据只有一条：仓库里有没有能独立运行的算法脚本。
只有 SKILL.md / prompt 的项目，对我们没有参考价值——那正是本项目明令禁止的
"让模型心算排盘"。
"""

from __future__ import annotations

import json
import urllib.request

HEADERS = {"User-Agent": "dsh-survey", "Accept": "application/vnd.github+json"}
REPOS = ["muyen/meihua-yishu", "0xfnzero/YiSphere", "HuangZhuoRui/milun",
         "ChesterRa/mingpan", "ChenJiangxi/BaziQA"]


def get(url: str):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    for repo in REPOS:
        try:
            info = get(f"https://api.github.com/repos/{repo}")
        except Exception as exc:  # noqa: BLE001
            print(f"\n=== {repo} ===\n  取仓库信息失败：{exc}")
            continue
        print(f"\n=== {repo} ===")
        print(f"  ★{info['stargazers_count']}  language={info['language']}  "
              f"size={info['size']}KB  default={info['default_branch']}  "
              f"pushed={info['pushed_at'][:10]}")
        print(f"  licence={(info.get('license') or {}).get('spdx_id')}")
        try:
            tree = get(f"https://api.github.com/repos/{repo}/git/trees/"
                       f"{info['default_branch']}?recursive=1")
            paths = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob"]
        except Exception as exc:  # noqa: BLE001
            print(f"  取目录失败：{exc}")
            continue
        code = [p for p in paths if p.endswith((".py", ".ts", ".js", ".dart", ".mjs"))]
        print(f"  文件 {len(paths)} 个，其中代码文件 {len(code)} 个")
        for p in code[:14]:
            print(f"    {p}")
        if len(code) > 14:
            print(f"    … 另有 {len(code) - 14} 个")
        skills = [p for p in paths if p.lower().endswith((".md",)) and
                  ("skill" in p.lower() or "prompt" in p.lower())]
        if skills:
            print(f"  提示词类文件：{skills[:6]}")


if __name__ == "__main__":
    main()
