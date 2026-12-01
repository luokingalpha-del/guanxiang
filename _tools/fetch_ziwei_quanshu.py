"""抓《紫微斗數全書》整卷原文快照 + 产原文纯文本（P4-2）。

为什么要这个脚本入库：docs/62 §6-2 要求引文能凭 `url + revision` **重取核对**。
所以抓取口径必须是一个能重跑的东西，而不是"我当时手工复制了一遍"。

## 三件事，按顺序

1. **取原始响应**：中文维基文库 MediaWiki API（`action=query&prop=revisions`），
   原始 JSON 先落 `_tools/_scratch/ziwei/`（该目录已被 .gitignore 忽略）。
   抓过的不重抓——重抓会把 revision id 换掉，而索引里记的就是抓取当时的 id。
2. **去 wiki 标记**：只去掉 `[[..]]` / `{{..}}` / 模板 / HTML 标签 / 行首结构符号 /
   多余空行。**不改标点、不合并句子、不补字、不转简体**（docs/62 §6-1）。
   古字与异体字一律照录：改了就等于替志愿者校勘，而我们没有影印本。
3. **落快照**：`engine/knowledge/data/canon/snapshots/ziwei-quanshu/<卷>.txt`。
   只有卷一/二/三三卷落快照；`紫微斗數全書` 主页是目录页，只取不落（理由见下方 `PAGES`）。

## 限速（docs/62 §9-B 第 2 条）

维基文库实测会 429。所以每次请求之间 `sleep 1.5s`；遇 429 / 5xx 先 `sleep 10s`
重试，最多 2 次；仍然失败就**如实记录 HTTP 码与前一次失败次数**，绝不把
"没取到"写成"这页不存在"——后者会让下一个人以为原典里没有这卷。

## 用仓库自带的 Python，不用 PowerShell 的 Invoke-RestMethod

`Invoke-RestMethod` 在本机对 zh.wikisource.org 的 TLS 握手直接失败（实测），
而 `_tools/python311` 的 `urllib.request` 正常。所以出网统一走这里，只用标准库。

跑法：

    .\\_tools\\python311\\python.exe _tools\\fetch_ziwei_quanshu.py            # 抓 + 转 + 落快照
    .\\_tools\\python311\\python.exe _tools\\fetch_ziwei_quanshu.py --dry-run  # 只看日志

`--refetch` 会无视缓存重新请求（revision 可能变，索引要跟着改，慎用）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon  # noqa: E402

API = "https://zh.wikisource.org/w/api.php"
USER_AGENT = "guanxiang-research/1.0 (citation verification)"
BOOK = "紫微斗數全書"

# 页面名 → (落仓用的卷名, 是否落快照)。
#
# 卷名必须与 `canon.snapshot_path(BOOK, 卷)` 的卷一致，也就是索引里 entry 的 `juan`
# ——两处各写一个名字，迟早就对不上。
#
# `紫微斗數全書` 主页只**取**、不落快照：它是全书的目录页（简体的卷/节标题），
# 用来核对"哪一节属于哪一卷"，但它没有段落条目可指。而 `snapshots/LICENSE-CANON.md`
# §2 要求本目录里的每个快照都能凭索引里的 url + revision 重取——目录页没有条目，
# 落进来就是一个无出处的文件。所以它留在 `_tools/_scratch/ziwei/`（不入库），
# revision 记在下方的抓取日志里。
PAGES: tuple[tuple[str, str, bool], ...] = (
    ("紫微斗數全書", "全覽", False),
    ("紫微斗數全書/卷一", "卷一", True),
    ("紫微斗數全書/卷二", "卷二", True),
    ("紫微斗數全書/卷三", "卷三", True),
)

SCRATCH = ROOT / "_tools" / "_scratch" / "ziwei"
SNAPSHOT_DIR = ROOT / "engine" / "knowledge" / "data" / "canon" / "snapshots" / "ziwei-quanshu"

SLEEP_BETWEEN = 1.5     # 每次请求之间
RETRY_SLEEP = 10.0      # 遇 429 / 5xx
MAX_RETRIES = 2         # 重试次数上限（即最多请求 3 次）


# ── 抓取 ────────────────────────────────────────────────────────────────────

def _request(title: str) -> tuple[int, str]:
    params = {
        "action": "query",
        "prop": "revisions",
        "rvslots": "main",
        "rvprop": "ids|content|timestamp",
        "format": "json",
        "formatversion": "2",
        "titles": title,
    }
    url = API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.status, response.read().decode("utf-8")


def fetch(title: str, *, refetch: bool = False) -> dict:
    """取一页的 revision；缓存命中不重抓。返回日志条目（不抛异常，失败写进 log）。"""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    raw_path = SCRATCH / (re.sub(r"[\\/:*?\"<>|]", "_", title) + ".json")
    log: dict = {"title": title, "http": None, "revid": None, "timestamp": None,
                 "bytes": 0, "attempts": 0, "retries": 0, "raw": str(raw_path),
                 "error": ""}

    if raw_path.is_file() and not refetch:
        payload = json.loads(raw_path.read_text(encoding="utf-8"))
        log["from_cache"] = True
    else:
        log["from_cache"] = False
        payload = None
        for attempt in range(1, MAX_RETRIES + 2):
            log["attempts"] = attempt
            if attempt > 1:
                log["retries"] += 1
            try:
                status, body = _request(title)
                log["http"] = status
                payload = json.loads(body)
                raw_path.write_text(body, encoding="utf-8")
                break
            except urllib.error.HTTPError as exc:      # 429 / 5xx 走重试
                log["http"] = exc.code
                log["error"] = f"attempt {attempt}: HTTP {exc.code}"
                if exc.code == 429 or 500 <= exc.code < 600:
                    time.sleep(RETRY_SLEEP)
                    continue
                break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                log["error"] = f"attempt {attempt}: {type(exc).__name__} {exc}"
                time.sleep(RETRY_SLEEP)
                continue
            finally:
                time.sleep(SLEEP_BETWEEN)

    if payload is None:
        return log

    pages = (payload.get("query") or {}).get("pages") or []
    if not pages:
        log["error"] = log["error"] or "响应里没有 pages"
        return log
    page = pages[0]
    if page.get("missing") is not None and "missing" in page:
        # 维基的 missing 可能是空串（falsy）——docs/62 §9-A 的教训：别当布尔值用
        log["error"] = log["error"] or "页面 missing"
        return log
    revisions = page.get("revisions") or []
    if not revisions:
        log["error"] = log["error"] or "没有 revisions"
        return log
    revision = revisions[0]
    content = (revision.get("slots") or {}).get("main", {}).get("content", "")
    log.update({"revid": revision.get("revid"), "timestamp": revision.get("timestamp"),
                "bytes": len(content.encode("utf-8")), "resolved_title": page.get("title")})
    log["content"] = content
    return log


# ── 去 wiki 标记（只去标记，不动文字）────────────────────────────────────────

# 页面顶部/底部的导航模板、分类、跨语言链接等，都是站点结构而不是书的内容。
# 只删"整行就是模板/分类"的行，不删行内的任何文字：行内模板一出现就报错，
# 逼人来判断，而不是让脚本猜该保留哪一半。
_DROP_LINE = re.compile(
    r"^\s*("
    r"\{\{.*\}\}"          # 整行模板
    r"|\[\[Category:[^\]]*\]\]"   # 分类
    r"|\[\[分类:[^\]]*\]\]"
    r"|__[A-Z]+__"
    r"|<[^>]+>"           # 整行 HTML
    r")\s*$"
)

_INLINE = (
    (re.compile(r"<ref[^>]*>.*?</ref>", re.S), ""),
    (re.compile(r"<ref[^>]*/\s*>"), ""),
    (re.compile(r"</?(?:br|hr|div|p|span|center|small|big|font|table|tr|td|th|ul|ol|li|"
                r"poem|onlyinclude|noinclude|includeonly|references)[^>]*/?>", re.I), ""),
    (re.compile(r"'''?"), ""),                     # 粗体/斜体
    (re.compile(r"<[^>]{1,80}>"), ""),             # 其余短标签
)


def _clean_links(text: str) -> str:
    """`[[甲|乙]]` → `乙`，`[[甲]]` → `甲`；`{{..}}` 整段模板删掉（不保留参数文字）。"""
    previous = None
    while previous != text:                       # 模板可能嵌套，删到稳定为止
        previous = text
        text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[[^\[\]|]*\|([^\[\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\[\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://[^\s\]]+\s+([^\]]*)\]", r"\1", text)   # 外链留标题
    text = re.sub(r"\[https?://[^\s\]]+\]", "", text)
    return text


def to_plain(wikitext: str) -> str:
    """wikitext → 纯文本。逐字照录：除了去标记，一个字都不动。"""
    lines_out: list[str] = []
    for line in wikitext.splitlines():
        if not line.strip():
            lines_out.append("")
            continue
        if _DROP_LINE.match(line):
            continue
        text = _clean_links(line)
        for pattern, replacement in _INLINE:
            text = pattern.sub(replacement, text)
        # 行首结构符号：== 标题 == 保留标题文字（它就是我们唯一的小节定位锚），
        # 但去掉等号；列表/缩进符号去掉符号本身，文字照留。
        text = re.sub(r"^\s*=+\s*(.*?)\s*=+\s*$", r"\1", text)
        text = re.sub(r"^[\s:;#*]+", "", text)
        text = text.replace("&nbsp;", " ").replace("&amp;", "&")
        text = text.replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
        lines_out.append(text)
    # 连续空行压成一个空行（版式噪声，不是内容）
    out: list[str] = []
    for line in lines_out:
        if not line.strip() and (not out or not out[-1].strip()):
            continue
        out.append(line)
    return "\n".join(out).strip() + "\n"


# ── 主流程 ──────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓《紫微斗數全書》快照")
    parser.add_argument("--refetch", action="store_true", help="无视缓存重新请求")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不落仓")
    args = parser.parse_args(argv)

    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    failed = 0
    print("| 页面 | HTTP | 失败次数 | revision | timestamp | 正文字节 | 快照 |")
    print("|---|---|---|---|---|---|---|")
    for title, juan, write_snapshot in PAGES:
        log = fetch(title, refetch=args.refetch)
        content = log.pop("content", "")
        if not content:
            failed += 1
            print(f"| {title} | {log['http']} | {log['retries']} | — | — | — | "
                  f"**失败**：{log['error']} |")
            continue
        plain = to_plain(content)
        target = canon.snapshot_path(BOOK, juan)
        if write_snapshot and not args.dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            # `newline="\n"`：不让 Windows 的 CRLF 把字节数改掉。
            # 快照必须逐字可比，换行符随平台变会让"同一份快照"在两台机器上字节不同。
            target.write_text(plain, encoding="utf-8", newline="\n")
        size = len(plain.encode("utf-8"))
        where = (f"{target.name}（{size} B"
                 f"{'，缓存' if log['from_cache'] else ''}）" if write_snapshot
                 else f"**不落快照**（目录页，纯文本 {size} B 留在 _scratch）")
        print(f"| {title}（{juan}） | {log['http']} | {log['retries']} | "
              f"{log['revid']} | {log['timestamp']} | {log['bytes']} | {where} |")
    if failed:
        print(f"\n**{failed}/{len(PAGES)} 页没取到**：先看上面的 HTTP 码，别把失败当成"
              "「原典里没有这卷」。", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
