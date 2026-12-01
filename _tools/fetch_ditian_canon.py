"""抓《滴天髓》（維基文庫《滴天髓輯要》本）到 `canon/snapshots/ditiansui/`。

跑法（手工，不进 CI——docs/62 §6-5：网络核对不是 pytest 的事）：
    .\\_tools\\python311\\python.exe _tools\\fetch_ditian_canon.py            # 全抓（联网）
    .\\_tools\\python311\\python.exe _tools\\fetch_ditian_canon.py --cached   # 只重渲染已落盘的 wikitext

## 页面结构是**核过**的，不是照抄旧记录

方案文件里记的是"30 个子页"，实测（`allpages&apprefix=滴天髓`，aplimit=200）是：

    滴天髓                  首页（=辑要总目：`==[[滴天髓/NN|篇名]]==` + `{{:滴天髓/NN}}` 逐篇嵌入）
    滴天髓/01 … 滴天髓/42    42 个子页，一篇一页，每页约 0.8–3 KB
    滴天髓闡微              任鐵樵注本，**另一部书**，不在本次抓取范围

所以快照按"篇"落：`snapshots/ditiansui/<篇名>.txt`，`juan` 就是篇名（`衰旺論` 等）。
篇名有两个独立来源互相钉住：首页总目的链接文字，与子页自己的 `{{Novel|滴天髓|篇名|…}}`；
两处不一致就中止，不猜哪个对。

## 三条约束（与 `fetch_bazi_canon.py` 同款，理由见那个文件的 docstring）

1. **逐字照录**：只去 wiki 标记，不做繁简转换、不改标点、不合并句子。
   `canon.verify_entry()` 用 sha256 + 子串两头核；改了字测试就会红。
2. **限速**：间隔 1.5s；429/5xx 睡 10s 重试两次；仍失败记进日志并 rc=1，
   **不许把失败当成"页面不存在"**。
3. **留证**：每页的 pageid/revid/timestamp/字节数、原始 API 响应（`api/*.json`）与
   原始 wikitext（`raw/*.txt`）都落进 `_tools/_scratch/ditiansui/`；
   索引里的 `revision` 只从那里读，生成器不许手写。

## 这里的模板削法比《三命通會》多一条

本书正文用 `{{color|red|{{+|經文句}}}}` 包经文，经文下面用 `:　　` 起注释行。
所以 **`{{+}}` 与 `{{color}}` 必须保留内文**——照 `fetch_bazi_canon.py` 那样"见模板就整块删"，
会把全书经文删光（只剩注释），而 sha256 与 `in` 校验**完全发现不了**（引文只要落在注释里
照样能通过）。因此这里按"保留内文 / 整块丢弃"两栏显式登记模板，遇到没登记的名字就报错退出，不猜。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.knowledge import canon  # noqa: E402

API = "https://zh.wikisource.org/w/api.php"
UA = "guanxiang-research/1.0 (citation verification)"
BOOK = "滴天髓"
SCRATCH = ROOT / "_tools" / "_scratch" / "ditiansui"
API_DIR = SCRATCH / "api"
RAW_DIR = SCRATCH / "raw"
LOG = SCRATCH / "revisions.json"
FETCH_LOG = SCRATCH / "fetch_log.json"

# 限速参数按实测调：1.5s 间隔连抓 9 页就吃 429（2026-12-01 本轮实测），
# 所以间隔抬到 3s、退避按 10s→20s→30s 递增（任务要求的下限是 1.5s / 10s×2，这里是往上加严）。
REQUEST_GAP = 3.0
RETRY_GAP = 10.0
RETRIES = 3

# 模板两栏：保留第几个位置参数 / 整块丢弃。**没登记的模板一律报错**（见模块 docstring）。
KEEP_TEMPLATES: dict[str, int] = {
    "+": 0,          # {{+|…}}：经文（加粗/放大），内文是第 0 个位置参数
    "color": 1,      # {{color|red|…}}：第 0 个是颜色，第 1 个才是内文
}
DROP_TEMPLATES = {"Novel", "Novel-f", "Header", "footer", "明朝作品", "wikipedia",
                  "Wikipedia", "DEFAULTSORT", "reflist"}

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REF = re.compile(r"<ref[^>]*>.*?</ref>", re.S)
_REF_SELF = re.compile(r"<ref[^>]*/>")
_TAG = re.compile(r"</?(?:onlyinclude|noinclude|includeonly|br|p|div|span|small|big|"
                  r"center|u|s|sup|sub|font|blockquote|poem|dl|dd|dt)[^>]*>")
_MAGIC = re.compile(r"__\w+__")
_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
_EXTERNAL = re.compile(r"\[(?:https?://\S+)\s*([^\]]*)\]")
_HEADING = re.compile(r"^(={3,6})\s*(.+?)\s*\1\s*$", re.M)
_QUOTE_APOSTROPHE = re.compile(r"'{2,5}")
_NOVEL_TITLE = re.compile(r"\{\{Novel\|([^|}]*)\|([^|}]*)\|")
_NUMBER = re.compile(re.escape(BOOK) + r"/(\d+)$")


class FetchError(RuntimeError):
    pass


def call(params: dict) -> dict:
    """发一次 API 请求（带限速重试）。429/5xx 与网络异常同等对待：退避后再来。"""
    query = {**params, "format": "json", "formatversion": "2"}
    url = f"{API}?{urllib.parse.urlencode(query)}"
    last: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last = exc
            if not (exc.code == 429 or 500 <= exc.code < 600):
                raise FetchError(f"HTTP {exc.code}：{url}") from exc
            if attempt < RETRIES:
                wait = RETRY_GAP * (attempt + 1)
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.isdigit():
                    wait = max(wait, float(retry_after))
                print(f"  [retry] HTTP {exc.code}，{wait:.0f}s 后第 {attempt + 1} 次重试")
                time.sleep(wait)
        except Exception as exc:                      # noqa: BLE001 —— 网络异常重试后记录
            last = exc
            if attempt < RETRIES:
                print(f"  [retry] {type(exc).__name__}，{RETRY_GAP * (attempt + 1):.0f}s 后"
                      f"第 {attempt + 1} 次重试")
                time.sleep(RETRY_GAP * (attempt + 1))
    raise FetchError(f"抓取失败（退避重试 {RETRIES} 次）：{url}：{last}")


def list_subpages() -> list[str]:
    """`allpages&apprefix=滴天髓` 的真实结果：只取 `滴天髓/NN` 形态的子页，按编号排。"""
    payload = call({"action": "query", "list": "allpages", "apprefix": BOOK,
                    "aplimit": "200"})
    if payload.get("continue"):
        raise FetchError(f"allpages 没列完（{payload['continue']}）：页数超过 aplimit")
    titles = [page["title"] for page in payload["query"]["allpages"]]
    subpages = [title for title in titles if _NUMBER.search(title)]
    if not subpages:
        raise FetchError(f"没有找到 {BOOK}/NN 形态的子页：{titles}")
    return sorted(subpages, key=lambda title: int(title.rsplit("/", 1)[1]))


def fetch_page(title: str) -> dict:
    """取一页的 revid / timestamp / size / wikitext（原始响应一起返回，好落盘留证）。"""
    payload = call({"action": "query", "prop": "revisions", "titles": title,
                    "rvslots": "main", "rvprop": "ids|content|timestamp|size"})
    page = payload["query"]["pages"][0]
    if "missing" in page:
        raise FetchError(f"维基文库没有这一页：{title}")
    revision = page["revisions"][0]
    return {"payload": payload, "title": page["title"], "pageid": page["pageid"],
            "revid": revision["revid"], "timestamp": revision["timestamp"],
            "size": revision.get("size"),
            "content": revision["slots"]["main"]["content"]}


def _split_template(body: str) -> list[str]:
    """按顶层 `|` 切模板参数（跳过 `{{…}}` 与 `[[…|…]]` 内部的竖线）。"""
    parts: list[str] = []
    depth_brace = depth_link = 0
    current: list[str] = []
    index = 0
    while index < len(body):
        pair = body[index:index + 2]
        if pair == "{{":
            depth_brace += 1
        elif pair == "}}":
            depth_brace -= 1
        elif pair == "[[":
            depth_link += 1
        elif pair == "]]":
            depth_link -= 1
        elif body[index] == "|" and depth_brace == 0 and depth_link == 0:
            parts.append("".join(current))
            current = []
            index += 1
            continue
        current.append(pair if pair in ("{{", "}}", "[[", "]]") else body[index])
        index += 2 if pair in ("{{", "}}", "[[", "]]") else 1
    parts.append("".join(current))
    return parts


def _render_templates(text: str, seen: set[str]) -> str:
    """由内向外交付模板：保留栏取内文，丢弃栏整块删，未登记的名字报错。"""
    pattern = re.compile(r"\{\{([^{}]*)\}\}")
    while True:
        match = pattern.search(text)
        if match is None:
            return text
        args = _split_template(match.group(1))
        name = args[0].strip()
        seen.add(name)
        if name in DROP_TEMPLATES:
            replacement = ""
        elif name in KEEP_TEMPLATES:
            keep = KEEP_TEMPLATES[name]
            positional = [item for item in args[1:] if "=" not in item]
            if len(positional) <= keep:
                raise FetchError(
                    f"模板 {{{{{name}}}}} 只有 {len(positional)} 个位置参数，"
                    f"取不到第 {keep} 个：{match.group(0)[:120]!r}")
            replacement = positional[keep]
        else:
            raise FetchError(
                f"没登记的模板 {{{{{name}}}}}：{match.group(0)[:120]!r}——"
                "先判断它是「保留内文」还是「整块丢弃」，登记进 "
                "KEEP_TEMPLATES / DROP_TEMPLATES 再来")
        text = text[:match.start()] + replacement + text[match.end():]


def _strip_tables(text: str) -> str:
    """把 `{|…|}` 表格压成"一行一行的单元格文字"。

    本书只有《源流論》用 wikitable 摆两个命例（`! 時 !! 日 !! 月 !! 年` 这种）。
    表格骨架是排版，不是原文；但格里的人名/干支是原文，不能删。所以：
    `{|`/`|}`/`|-` 三行删掉，单元格行只去掉行首 `!`/`|` 并把 `!!`/`||` 换成空格。
    只在表格状态内做，免得把正文里偶然以竖线开头的行吃掉。
    """
    lines: list[str] = []
    in_table = False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("{|"):
            in_table = True
            continue
        if stripped.startswith("|}"):
            in_table = False
            continue
        if in_table:
            if stripped.startswith("|-"):
                continue
            if stripped.startswith("!"):
                cells = [cell.strip() for cell in stripped.lstrip("!").split("!!")]
            elif stripped.startswith("|"):
                cells = [cell.strip() for cell in stripped.lstrip("|").split("||")]
            else:
                cells = [stripped]
            lines.append(" ".join(cell for cell in cells if cell))
            continue
        lines.append(line)
    return "\n".join(lines)


def strip_markup(wikitext: str) -> tuple[str, set[str]]:
    """去 wiki 标记，保留字符本身。`seen` 返回本次遇到的模板名（给日志留证）。"""
    seen: set[str] = set()
    text = _HTML_COMMENT.sub("", wikitext)
    text = _REF.sub("", text)
    text = _REF_SELF.sub("", text)
    text = _render_templates(text, seen)
    text = _TAG.sub("\n", text)
    text = _MAGIC.sub("", text)
    text = _EXTERNAL.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _QUOTE_APOSTROPHE.sub("", text)
    text = _HEADING.sub(lambda m: f"\n【{m.group(2)}】\n", text)
    text = _strip_tables(text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&quot;", '"'))
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return text.strip() + "\n", seen


def _safe(title: str) -> str:
    return title.replace("/", "_").replace(":", "_")


def section_titles(main_content: str) -> dict[str, str]:
    """首页里 `[[滴天髓/NN|篇名]]` 的映射。篇名的唯一起点就是首页那张总目。"""
    pairs = re.findall(re.escape(BOOK) + r"/(\d+)\|([^\]|]+)\]\]", main_content)
    return {number: name.strip() for number, name in pairs}


def _store(page: dict, fetch_log: dict) -> None:
    """原始 API 响应与原始 wikitext 落盘——生成器只许从这里读 revision。

    `fetch_log.json` 立刻记一笔 `fetched_at`：429 打断后 `--resume` 续抓时，
    续抓的那几页才是本刻，先前那几页要如实记成更早的时刻。
    """
    (API_DIR / (_safe(page["title"]) + ".json")).write_text(
        json.dumps(page["payload"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")
    (RAW_DIR / (_safe(page["title"]) + ".txt")).write_bytes(
        page["content"].encode("utf-8"))
    fetch_log[page["title"]] = {
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "url": f"https://zh.wikisource.org/wiki/{page['title']}",
        "revid": page["revid"],
    }
    FETCH_LOG.write_text(json.dumps(fetch_log, ensure_ascii=False, indent=2,
                                    sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")


def _restore(title: str, fetch_log: dict) -> dict | None:
    """从已落盘的 raw/api 复原一页（revid 等仍取自当时那份 API 响应）。没抓过就返回 None。"""
    if title not in fetch_log:
        return None
    api_file = API_DIR / (_safe(title) + ".json")
    raw_file = RAW_DIR / (_safe(title) + ".txt")
    if not (api_file.is_file() and raw_file.is_file()):
        return None
    payload = json.loads(api_file.read_text(encoding="utf-8"))
    page = payload["query"]["pages"][0]
    revision = page["revisions"][0]
    return {"payload": payload, "title": page["title"], "pageid": page["pageid"],
            "revid": revision["revid"], "timestamp": revision["timestamp"],
            "size": revision.get("size"),
            "content": raw_file.read_text(encoding="utf-8")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓《滴天髓》到 canon/snapshots")
    parser.add_argument("--cached", action="store_true",
                        help="不联网：只用已落盘的 raw/*.txt + api/*.json 重渲染快照")
    parser.add_argument("--resume", action="store_true",
                        help="联网补抓：已经落过盘的页直接复用，只抓缺的（429 打断后用）")
    args = parser.parse_args(argv)

    for directory in (SCRATCH, API_DIR, RAW_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    log: dict = json.loads(LOG.read_text(encoding="utf-8")) if LOG.is_file() else {}
    fetch_log: dict = (json.loads(FETCH_LOG.read_text(encoding="utf-8"))
                       if FETCH_LOG.is_file() else {})
    failures: list[str] = []
    pages: dict[str, dict] = {}

    try:
        if args.cached:
            titles = [BOOK] + [row["page"] for row in log.values()
                               if isinstance(row, dict) and row.get("page") != BOOK]
            for title in titles:
                page = _restore(title, fetch_log)
                if page is None:
                    raise FetchError(f"{title} 没有落过盘的 raw/api，--cached 无从复原")
                pages[title] = page
            subpages = [title for title in pages if title != BOOK]
        else:
            reused = _restore(BOOK, fetch_log) if args.resume else None
            if reused is not None:
                pages[BOOK] = reused
                print(f"[reuse] {BOOK} revid={reused['revid']}")
            else:
                pages[BOOK] = fetch_page(BOOK)
                _store(pages[BOOK], fetch_log)
                print(f"[ok] {BOOK} revid={pages[BOOK]['revid']} "
                      f"({len(pages[BOOK]['content'])} chars)")
                time.sleep(REQUEST_GAP)
            subpages = list_subpages()
            numbers_in_index = sorted(section_titles(pages[BOOK]["content"]), key=int)
            if numbers_in_index != [title.rsplit("/", 1)[1] for title in subpages]:
                raise FetchError(
                    f"首页总目的篇号 {numbers_in_index} 与 allpages 的子页 "
                    f"{[t.rsplit('/', 1)[1] for t in subpages]} 对不上："
                    "要么总目缺篇，要么 allpages 多列了子页，先查清")
            print(f"allpages 实测子页 {len(subpages)} 页：{subpages[0]} … {subpages[-1]}")
            for title in subpages:
                reused = _restore(title, fetch_log) if args.resume else None
                if reused is not None:
                    pages[title] = reused
                    print(f"[reuse] {title} revid={reused['revid']}")
                    continue
                pages[title] = fetch_page(title)
                _store(pages[title], fetch_log)
                print(f"[ok] {title} revid={pages[title]['revid']} "
                      f"({len(pages[title]['content'])} chars)")
                time.sleep(REQUEST_GAP)
    except Exception as exc:                          # noqa: BLE001 —— 抓取失败要让报告说清楚
        print(f"[FAIL] {exc}")
        failures.append(str(exc))

    if failures:
        print("抓取没完成，本次不落快照也不改 revisions.json：")
        for line in failures:
            print("  -", line)
        return 1

    main_content = pages[BOOK]["content"]
    titles_in_index = section_titles(main_content)
    new_log: dict = {}
    for title, page in pages.items():
        if title == BOOK:
            continue
        number = title.rsplit("/", 1)[1]
        juan = titles_in_index.get(number, "")
        if not juan:
            failures.append(f"{title}: 首页总目里没有第 {number} 篇的篇名")
            continue
        # 篇名两处独立对得上：首页总目的链接文字 与 子页自己的 {{Novel|书|篇名|…}}
        declared = _NOVEL_TITLE.match(page["content"])
        if declared and declared.group(2).strip() != juan:
            failures.append(f"{title}: 首页总目写 {juan!r}，子页 {{Novel}} 写 "
                            f"{declared.group(2).strip()!r}——篇名有分歧，先查清再落快照")
            continue
        try:
            clean, seen = strip_markup(page["content"])
        except FetchError as exc:
            failures.append(f"{title}: {exc}")
            continue
        path = canon.snapshot_path(BOOK, juan)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(clean.encode("utf-8"))       # UTF-8 + LF：不走文本模式换行转换
        ratio = len(clean) / max(1, len(page["content"]))
        new_log[juan] = {
            "page": title, "pageid": page["pageid"], "revid": page["revid"],
            "timestamp": page["timestamp"], "fetched_at": fetch_log[title]["fetched_at"],
            "page_size": page["size"], "templates": sorted(seen),
            "raw_sha256": hashlib.sha256(page["content"].encode("utf-8")).hexdigest(),
            "snapshot_bytes": path.stat().st_size,
            "snapshot_chars": len(clean),
            "snapshot_sha256": hashlib.sha256(clean.encode("utf-8")).hexdigest(),
            "snapshot_path": str(path.relative_to(ROOT)).replace("\\", "/"),
        }
        flag = "  [薄]" if ratio < 0.5 else ""
        print(f"  -> {juan}（{len(clean)} 字，留存 {ratio:.0%}）{flag}")

    if failures:
        LOG.write_text(json.dumps(new_log, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")
        print("部分页面没落成，见上；revisions.json 只记了成功的那些：")
        for line in failures:
            print("  -", line)
        return 1

    new_log["_main"] = {
        "page": BOOK, "pageid": pages[BOOK]["pageid"], "revid": pages[BOOK]["revid"],
        "timestamp": pages[BOOK]["timestamp"],
        "fetched_at": fetch_log[BOOK]["fetched_at"],
        "page_size": pages[BOOK]["size"],
        "raw_sha256": hashlib.sha256(main_content.encode("utf-8")).hexdigest(),
    }
    LOG.write_text(json.dumps(new_log, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"\n日志：{LOG.relative_to(ROOT)}（{len(new_log) - 1} 篇 + 首页）")
    print(f"快照目录：{canon.SNAPSHOT_DIR / canon.book_slug(BOOK)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
