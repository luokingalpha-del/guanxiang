"""核对用户列出的塔罗项目：是否真实存在、许可证、体量、数据文件。

只读外部数据。用户给的清单是二手信息（可能是模型生成的摘要），
所以这里不采信描述，只采信 GitHub API 的字段。

注意未认证 API 的限流：search 10 次/分钟，core 60 次/小时。
所以先 search 一轮把候选定下来，再对少数几个取 tree。
"""

import json
import subprocess
import sys
import time

QUERIES = ["tarot-lab", "tarot-skill", "tarot-waite skill", "lingxi-tarot",
           "tarot-web", "Tarocard", "tarot-divination-app"]


def api(url: str) -> dict:
    out = subprocess.run(["curl.exe", "-sSL", "-H", "Accept: application/vnd.github+json", url],
                         capture_output=True)
    text = out.stdout.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"_raw": text[:300]}


def main() -> int:
    for q in QUERIES:
        data = api(f"https://api.github.com/search/repositories?q={q.replace(' ', '+')}&per_page=5")
        items = data.get("items")
        print("=" * 78)
        print(f"查询：{q}")
        if items is None:
            print("  ", json.dumps(data, ensure_ascii=False)[:200])
            time.sleep(2)
            continue
        print(f"  命中 {data.get('total_count')} 个，取前 {len(items)}：")
        for it in items:
            lic = (it.get("license") or {})
            lic_id = lic.get("spdx_id") or "无"
            print(f"    {it['full_name']:42s} ★{it['stargazers_count']:<5d} "
                  f"{lic_id:12s} {it['size']:>6d}KB  {it['pushed_at'][:10]}")
            desc = (it.get("description") or "").replace("\n", " ")[:90]
            print(f"       {desc}")
        time.sleep(2)
    return 0


if __name__ == "__main__":
    sys.exit(main())