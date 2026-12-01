"""抓八字原典（三命通會九卷 / 淵海子平 / 滴天髓）到 `engine/knowledge/data/canon/snapshots/`。

跑法（手工，不进 CI——docs/62 §6-5：网络核对不是 pytest 的事）：
    .\\_tools\\python311\\python.exe _tools\\fetch_bazi_canon.py            # 全抓
    .\\_tools\\python311\\python.exe _tools\\fetch_bazi_canon.py --only 三命通會/卷三

三条约束，都是踩过坑才写下来的：

1. **逐字照录**：本脚本只做"去 wiki 标记"，不做繁简转换、不改标点、不合并句子。
   `engine/knowledge/canon.py::verify_entry()` 会用 sha256 + 子串两头核对；
   脚本如果把字改了，测试会红——这是有意的，别在这里"顺手修一下错字"。
2. **限速**：维基文库会 429（docs/62 §9-B 第 2 条）。请求间隔 1.5s，
   429/5xx 睡 10s 重试两次；仍失败就记进 `revisions.json` 并 rc=1，
   **不许把失败当成"页面不存在"**。
3. **留证**：每页的 pageid / revid / timestamp / 原始字节数与快照字节数都写进
   `_tools/_scratch/bazi/revisions.json`，索引文件里的 `revision` 就是这里的 revid。

`{{Novel|...}}` 之类的模板、`<onlyinclude>`、`[[A|B]]`、`'''`、`<ref>` 都在去标记范围内；
小节标题 `==論天乙貴人==` 转成 `【論天乙貴人】` 保留下来，因为索引的段落定位键要能对上它。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://zh.wikisource.org/w/api.php"
UA = "guanxiang-research/1.0 (citation verification)"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.knowledge import canon  # noqa: E402

SCRATCH = ROOT / "_tools" / "_scratch" / "bazi"
REQUEST_GAP = 1.5
RETRY_GAP = 10.0
RETRIES = 2

# (书名, 快照里的卷名, 维基文库页名)
PAGES: list[tuple[str, str, str]] = [
    ("三命通會", "卷一", "三命通會/卷一"),
    ("三命通會", "卷二", "三命通會/卷二"),
    ("三命通會", "卷三", "三命通會/卷三"),
    ("三命通會", "卷四", "三命通會/卷四"),
    ("三命通會", "卷五", "三命通會/卷五"),
    ("三命通會", "卷六", "三命通會/卷六"),
    ("三命通會", "卷七", "三命通會/卷七"),
    ("三命通會", "卷八", "三命通會/卷八"),
    ("三命通會", "卷九", "三命通會/卷九"),
    ("淵海子平", "全書", "淵海子平"),
]


def fetch(title: str) -> dict:
    params = {"action": "query", "prop": "revisions", "titles": title,
              "rvslots": "main", "rvprop": "ids|content|timestamp|size",
              "format": "json", "formatversion": "2"}
    url = f"{API}?{urllib.parse.urlencode(params)}"
    last: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
            page = payload["query"]["pages"][0]
            if "missing" in page:
                # 空串 missing 才是"不存在"；把它当成不存在要显式判断（docs/62 §9-A 的坑）
                raise LookupError(f"维基文库没有这一页：{title}")
            revision = page["revisions"][0]
            return {"title": page["title"], "pageid": page["pageid"],
                    "revid": revision["revid"], "timestamp": revision["timestamp"],
                    "size": revision.get("size"),
                    "content": revision["slots"]["main"]["content"]}
        except Exception as exc:                      # noqa: BLE001 —— 网络异常要重试后记录
            last = exc
            if attempt < RETRIES:
                time.sleep(RETRY_GAP)
    raise RuntimeError(f"抓取失败（重试 {RETRIES} 次）：{title}：{last}")


_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
_REF = re.compile(r"<ref[^>]*>.*?</ref>", re.S)
_REF_SELF = re.compile(r"<ref[^>]*/>")
_TAG = re.compile(r"</?(?:onlyinclude|noinclude|includeonly|br|p|div|span|small|big|"
                  r"center|u|s|sup|sub|font|blockquote)[^>]*>")
_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.M)
_QUOTE_APOSTROPHE = re.compile(r"'{2,5}")
_EXTERNAL = re.compile(r"\[(?:https?://\S+)\s*([^\]]*)\]")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)


def strip_markup(wikitext: str) -> str:
    """去 wiki 标记，保留字符本身。改字即为违规（见模块 docstring 第 1 条）。"""
    text = _HTML_COMMENT.sub("", wikitext)
    text = _REF.sub("", text)
    text = _REF_SELF.sub("", text)
    # 模板可能嵌套：反复剥，直到不再变化（但不能把 {{ 里夹带的正文一起吃掉——
    # 三命通會的 {{Novel|...}} 只在页首，剥完就没了）
    previous = None
    while previous != text:
        previous = text
        text = _TEMPLATE.sub("", text)
    text = _TAG.sub("\n", text)
    text = _EXTERNAL.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _QUOTE_APOSTROPHE.sub("", text)
    text = _HEADING.sub(lambda m: f"\n【{m.group(2)}】\n", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<") \
               .replace("&gt;", ">").replace("&quot;", '"')
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓八字原典到 canon/snapshots")
    parser.add_argument("--only", help="只抓某一页（页名）")
    args = parser.parse_args(argv)

    SCRATCH.mkdir(parents=True, exist_ok=True)
    log_path = SCRATCH / "revisions.json"
    log: dict = json.loads(log_path.read_text(encoding="utf-8")) if log_path.is_file() else {}
    failures: list[str] = []

    targets = [row for row in PAGES if not args.only or row[2] == args.only]
    for book, juan, title in targets:
        try:
            page = fetch(title)
        except Exception as exc:                      # noqa: BLE001
            print(f"[FAIL] {title}: {exc}")
            failures.append(f"{title}: {exc}")
            continue
        clean = strip_markup(page["content"])
        path = canon.snapshot_path(book, juan)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(clean, encoding="utf-8")
        raw = SCRATCH / (title.replace("/", "_") + ".txt")
        raw.write_text(page["content"], encoding="utf-8")
        log[title] = {
            "book": book, "juan": juan,
            "pageid": page["pageid"], "revid": page["revid"],
            "timestamp": page["timestamp"], "page_size": page["size"],
            "raw_sha256": hashlib.sha256(page["content"].encode("utf-8")).hexdigest(),
            "snapshot_bytes": path.stat().st_size,
            "snapshot_sha256": hashlib.sha256(clean.encode("utf-8")).hexdigest(),
            "snapshot_path": str(path.relative_to(ROOT)).replace("\\", "/"),
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        print(f"[ok] {title} revid={page['revid']} -> {juan} "
              f"({path.stat().st_size} bytes)")
        time.sleep(REQUEST_GAP)

    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(f"\n日志：{log_path}（{len(log)} 页）")
    if failures:
        print("失败清单：")
        for line in failures:
            print("  -", line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
