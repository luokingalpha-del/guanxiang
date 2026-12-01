"""抓《梅花易數》三卷到 `engine/knowledge/data/canon/snapshots/meihua-yishu/`。

跑法（手工，不进 CI——docs/62 §6-5：网络核对不是 pytest 的事）：
    .\\_tools\\python311\\python.exe _tools\\fetch_meihua_canon.py
    .\\_tools\\python311\\python.exe _tools\\fetch_meihua_canon.py --only 梅花易數/卷二

## 与 `fetch_bazi_canon.py` 的关系

去标记的口径**故意照抄**那支脚本（去 `<ref>`/注释/外部链、`[[A|B]]` 取 B、
`''`/`'''` 只去标记、`==小節==` → `【小節】`、空白归一、`\\n{3,}` → 空行），
因为两个快照目录要能被同一套"引文逐字"判据核。差别只有三处，都是本书实际踩到的：

1. **`<poem>` 要算在标签里**。卷三《諸事響應歌》整篇包在 `<poem>` 里，卷二也有一处。
   那支脚本的 `_TAG` 白名单里没有 `poem`，照抄会把 `<poem>` 原样留在快照正文里——
   而"快照是原典正文"这句话就不成立了。
2. **一级标题 `=卷一=` 也要转成 `【卷一】`**。那支脚本的标题正则只认 `={2,6}`；
   本书三卷的卷名恰是一级标题，漏掉它快照就少了一行卷名，键前缀与卷次的对应在快照里看不到。
3. **本书没有模板/表格/脚注**（三卷实测：`{{` 0 处、`[[` 0 处、`<ref` 0 处、`{|` 0 处），
   所以不需要那支脚本里"反复剥嵌套模板"的循环。抓完由 `strip_markup` 的断言兜底：
   剥完还残留任何 wiki 标记（`{{`、`[[`、`<tag>`、`'''`）就当场抛错，不落盘。

## 三条约束（与八字那支同）

1. **逐字照录**：不转换繁简、不改标点、不合并句子。`canon.verify_entry()` 会用
   sha256 + 子串两头核对，脚本改一个字，索引与测试就红——这是有意的。
2. **限速**：请求间隔 1.5s，429/5xx 按 10s×2 退避重试；仍失败就记失败清单并 rc=1，
   **不许把 429 当成"页面不存在"**（docs/62 §9-B 第 2 条）。
3. **留证**：pageid / revid / **该版本的 timestamp** / 原始字节数 / 快照字节数都写进
   `_tools/_scratch/meihua/revisions.json`。索引里的 `revision` 就是这里的 `revid`，
   `retrieved_at` 就是这里的 `timestamp`（**版本时间戳，不是抓取时刻**，docs/63 §2-3）。
   抓取时刻另记 `fetched_at`，只在报告里用。

## 页名怎么定的

`action=query&list=allpages&apprefix=梅花易數` 实测只有 4 页：
`梅花易數`（目录页）、`梅花易數/卷一`、`梅花易數/卷二`、`梅花易數/卷三`。
没有重定向、没有异名（`redirects` 与 `normalized` 都没返回），所以页名就是
`梅花易數/卷<汉字数字>`，卷名与快照文件名同形。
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

BOOK = "梅花易數"
SCRATCH = ROOT / "_tools" / "_scratch" / "meihua"
REQUEST_GAP = 1.5
RETRY_GAP = 10.0
RETRIES = 2

# (卷名，维基文库页名)
PAGES: list[tuple[str, str]] = [
    ("卷一", "梅花易數/卷一"),
    ("卷二", "梅花易數/卷二"),
    ("卷三", "梅花易數/卷三"),
]

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REF = re.compile(r"<ref[^>]*>.*?</ref>", re.S)
_REF_SELF = re.compile(r"<ref[^>]*/>")
_TAG = re.compile(r"</?(?:onlyinclude|noinclude|includeonly|poem|br|p|div|span|small|big|"
                  r"center|u|s|sup|sub|font|blockquote)[^>]*>")
_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
_HEADING = re.compile(r"^(={1,6})\s*(.+?)\s*\1\s*$", re.M)
_QUOTE_APOSTROPHE = re.compile(r"'{2,5}")
_EXTERNAL = re.compile(r"\[(?:https?://\S+)\s*([^\]]*)\]")

# 剥完还不许出现的残mark：出现说明白名单漏了标记，宁可中止也不落一份"带标记的原典"
_RESIDUE = ("{{", "}}", "[[", "]]", "'''", "{|", "<ref", "&nbsp;")


class MarkupResidue(RuntimeError):
    pass


def strip_markup(wikitext: str) -> str:
    """去 wiki 标记，保留字符本身。改字即为违规（见模块 docstring 第 1 条）。"""
    text = _HTML_COMMENT.sub("", wikitext)
    text = _REF.sub("", text)
    text = _REF_SELF.sub("", text)
    text = _TAG.sub("\n", text)
    text = _EXTERNAL.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _QUOTE_APOSTROPHE.sub("", text)
    text = _HEADING.sub(lambda m: f"\n【{m.group(2)}】\n", text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&quot;", '"'))
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip() + "\n"

    residue = [token for token in _RESIDUE if token in text]
    if residue:
        raise MarkupResidue(f"剥完仍有 wiki 标记残留 {residue}：先补白名单，别写带标记的快照")
    return text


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
                raise LookupError(f"维基文库没有这一页：{title}")
            revision = page["revisions"][0]
            return {"title": page["title"], "pageid": page["pageid"],
                    "revid": revision["revid"], "timestamp": revision["timestamp"],
                    "size": revision.get("size"),
                    "content": revision["slots"]["main"]["content"]}
        except Exception as exc:                      # noqa: BLE001 —— 网络异常要重试后记录
            last = exc
            print(f"  [retry {attempt}] {title}: {exc}", flush=True)
            if attempt < RETRIES:
                time.sleep(RETRY_GAP * (attempt + 1))
    raise RuntimeError(f"抓取失败（重试 {RETRIES} 次）：{title}：{last}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓《梅花易數》三卷到 canon/snapshots")
    parser.add_argument("--only", help="只抓某一页（页名，如 梅花易數/卷二）")
    args = parser.parse_args(argv)

    SCRATCH.mkdir(parents=True, exist_ok=True)
    log_path = SCRATCH / "revisions.json"
    log: dict = json.loads(log_path.read_text(encoding="utf-8")) if log_path.is_file() else {}
    failures: list[str] = []

    targets = [row for row in PAGES if not args.only or row[1] == args.only]
    for index, (juan, title) in enumerate(targets):
        if index:
            time.sleep(REQUEST_GAP)          # 页与页之间留间隔（429 是实测过的）
        try:
            page = fetch(title)
        except Exception as exc:                      # noqa: BLE001
            print(f"[FAIL] {title}: {exc}", flush=True)
            failures.append(f"{title}: {exc}")
            continue
        try:
            clean = strip_markup(page["content"])
        except MarkupResidue as exc:
            print(f"[FAIL] {title}: {exc}", flush=True)
            failures.append(f"{title}: {exc}")
            continue
        path = canon.snapshot_path(BOOK, juan)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(clean, encoding="utf-8", newline="\n")
        raw = SCRATCH / (title.replace("/", "_") + ".wikitext")
        raw.write_text(page["content"], encoding="utf-8", newline="\n")
        log[title] = {
            "book": BOOK, "juan": juan,
            "pageid": page["pageid"], "revid": page["revid"],
            "timestamp": page["timestamp"], "page_size": page["size"],
            "raw_chars": len(page["content"]),
            "raw_sha256": hashlib.sha256(page["content"].encode("utf-8")).hexdigest(),
            "snapshot_bytes": path.stat().st_size,
            "snapshot_chars": len(clean),
            "snapshot_sha256": hashlib.sha256(clean.encode("utf-8")).hexdigest(),
            "snapshot_path": str(path.relative_to(ROOT)).replace("\\", "/"),
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        print(f"[ok] {title} revid={page['revid']} ts={page['timestamp']} -> {juan} "
              f"({path.stat().st_size} bytes / {len(clean)} chars)", flush=True)

    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
    print(f"\n日志：{log_path}（{len(log)} 页）")
    if failures:
        print("失败清单：")
        for line in failures:
            print("  -", line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
