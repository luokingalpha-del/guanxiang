"""抓 Waite《The Pictorial Key to the Tarot》(1911) 在英文维基文库的页面坐标。

**为什么有这个脚本**：`engine/tarot/data/waite-1911.json` 里的 `revision` / `timestamp`
是"这条引用可以凭 url + revision 重取核对"的前提（docs/62 §6-2 的四件套）。
坐标不能手抄，只能抓；抓完把原始响应留在 `_tools/_scratch/tarot/`，好让下一次复核对得上。

**只用标准库**（`urllib.request` + `json`）：PowerShell 的 `Invoke-RestMethod`
在本机 TLS 握手失败，所以出网这件事交给仓库自带的 Python。

限速与重试（照 docs/62 §9-B-2 的实测：文库会 429）：
- 请求之间 `SLEEP_SECONDS`；429 / 5xx 时停 `RETRY_SECONDS` 再来，最多 `MAX_RETRIES` 次；
- 重试用尽就如实报 HTTP 码并退出非 0，**不把 429 当成"页面不存在"**。

用法：
    .\\_tools\\python311\\python.exe _tools\\fetch_waite_revisions.py
    .\\_tools\\python311\\python.exe _tools\\fetch_waite_revisions.py --verify
    .\\_tools\\python311\\python.exe _tools\\fetch_waite_revisions.py --dry-run

`--verify` 会额外抓 Part III 的渲染文本，逐条核对 `card_pages` 里的
「章节 / 牌名 / 花色小标题」真的出现在页面上——这一步是防"按大概写的映射"。
默认不抓（一个页面 200 KB，且文库会限速）。
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://en.wikisource.org/w/api.php"
UA = "guanxiang-research/1.0 (citation verification)"
SLEEP_SECONDS = 1.5
RETRY_SECONDS = 10.0
MAX_RETRIES = 2
PREFIX = "The Pictorial Key to the Tarot"

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / "_tools" / "_scratch" / "tarot"
OUT = ROOT / "engine" / "tarot" / "data" / "waite-1911.json"

# 页面结构（**从页面上读到的**，不是按大概写的）：Part III §2 罩着四花色小标题，
# §3 是 1–21 + Zero 的逐牌条目。`--verify` 会把这些字符串逐条回页面上核对。
# 页面上 § 标记与标题是分开两行（`§ 1\n\nDistinction between...`），
# 所以这里按 (标记, 标题) 成对记，核对时两半分别回页面找。
SUIT_SECTIONS = ["THE SUIT OF WANDS", "THE SUIT OF CUPS",
                 "THE SUIT OF SWORDS", "THE SUIT OF PENTACLES"]
EXPECTED_SECTIONS: dict[str, list[tuple[str, str]]] = {
    f"{PREFIX}/Preface": [],
    f"{PREFIX}/Part 1": [("", "The Veil and its Symbols")],
    f"{PREFIX}/Part 2": [
        ("§ 1", "THE TAROT AND SECRET TRADITION"),
        ("§ 2", "THE TRUMPS MAJOR AND THEIR INNER SYMBOLISM"),
        ("§ 3", "Conclusion as to the Greater Keys"),
    ],
    f"{PREFIX}/Part 3": [
        ("§ 1", "Distinction between the Greater and Lesser Arcana"),
        ("§ 2", "THE LESSER ARCANA"),
        ("§ 3", "THE GREATER ARCANA AND THEIR DIVINATORY MEANINGS"),
        ("§ 4", "SOME ADDITIONAL MEANINGS OF THE LESSER ARCANA"),
        ("§ 5", "THE RECURRENCE OF CARDS IN DEALING"),
        ("§ 6", "THE ART OF TAROT DIVINATION"),
        ("§ 7", "An Ancient Celtic Method of Divination"),
        ("§ 8", "An Alternative Method of Reading the Tarot Cards"),
        ("§ 9", "The Method of Reading by Means of Thirty-five Cards"),
    ],
    f"{PREFIX}/Bibliography": [],
}

# 牌名 → (花色英文, 页面上的条目名)。大小阿卡纳的占卜义都在 Part III：
# 小牌在 §2（四花色各 14 张），大牌在 §3（1–21 加上排在 21 之后的 Zero）。
SUITS_EN = {"权杖": "WANDS", "圣杯": "CUPS", "宝剑": "SWORDS", "星币": "PENTACLES"}
RANKS_EN = {"Ace": "Ace", "二": "Two", "三": "Three", "四": "Four", "五": "Five",
            "六": "Six", "七": "Seven", "八": "Eight", "九": "Nine", "十": "Ten",
            "侍从": "Page", "骑士": "Knight", "皇后": "Queen", "国王": "King"}
MAJORS_EN = {
    "愚者": "Zero. The Fool.", "魔术师": "1. The Magician.",
    "女祭司": "2. The High Priestess.", "女皇": "3. The Empress.",
    "皇帝": "4. The Emperor.", "教皇": "5. The Hierophant.",
    "恋人": "6. The Lovers.", "战车": "7. The Chariot.",
    "力量": "8. Fortitude.", "隐士": "9. The Hermit.",
    "命运之轮": "10. Wheel of Fortune.", "正义": "11. Justice.",
    "倒吊人": "12. The Hanged Man.", "死神": "13. Death.",
    "节制": "14. Temperance.", "恶魔": "15. The Devil.",
    "高塔": "16. The Tower.", "星星": "17. The Star.",
    "月亮": "18. The Moon.", "太阳": "19. The Sun.",
    "审判": "20. The Last Judgment.", "世界": "21. The World.",
}

SECTION_MINORS = "§ 2 THE LESSER ARCANA"
SECTION_MAJORS = "§ 3 THE GREATER ARCANA AND THEIR DIVINATORY MEANINGS"
PART3 = f"{PREFIX}/Part 3"


def _call(params: dict, tag: str, dry_run: bool = False) -> dict:
    """一次 MediaWiki API 调用：限速 + 429/5xx 重试 + 原始响应落 scratch。"""
    query = {**params, "format": "json", "formatversion": "2"}
    url = API + "?" + urllib.parse.urlencode(query)
    if dry_run:
        print(f"[dry-run] {tag}: {url}")
        return {}
    last = ""
    for attempt in range(MAX_RETRIES + 1):
        if attempt:
            print(f"  第 {attempt} 次重试（上次 {last}），等 {RETRY_SECONDS:.0f}s",
                  file=sys.stderr)
            time.sleep(RETRY_SECONDS)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read().decode("utf-8")
                print(f"HTTP {resp.status} {tag}")
                data = json.loads(body)
                SCRATCH.mkdir(parents=True, exist_ok=True)
                (SCRATCH / f"{tag}.json").write_text(body, encoding="utf-8")
                time.sleep(SLEEP_SECONDS)
                return data
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            print(f"{last} {tag}", file=sys.stderr)
            if exc.code == 429 or 500 <= exc.code < 600:
                continue
            raise SystemExit(f"抓取失败：{last}（{tag}）")
        except urllib.error.URLError as exc:  # 网络层失败也重试，但要如实报
            last = f"URLError {exc.reason}"
            print(f"{last} {tag}", file=sys.stderr)
            continue
    raise SystemExit(f"抓取失败：{last}（重试 {MAX_RETRIES} 次用尽，{tag}）")


def discover(dry_run: bool = False) -> tuple[str, list[str]]:
    """确认真实页名：先按前缀列全部子页，再用索引页的 links 交叉验证。"""
    pages = _call({"action": "query", "list": "allpages", "appnamespace": "0",
                   "apprefix": PREFIX, "aplimit": "200"}, "allpages", dry_run)
    titles = [p["title"] for p in ((pages.get("query") or {}).get("allpages") or [])]
    if dry_run:
        return PREFIX, []
    roots = [t for t in titles if "/" not in t]
    if len(roots) != 1:
        raise SystemExit(f"索引页名不唯一，无法确定根页面：{roots}")
    root = roots[0]
    linked = _call({"action": "query", "prop": "links", "plnamespace": "0",
                    "pllimit": "500", "titles": root}, "index-links")
    links = sorted(
        link["title"]
        for page in ((linked.get("query") or {}).get("pages") or [])
        for link in (page.get("links") or [])
        if link.get("title", "").startswith(root + "/")
    )
    children = sorted(t for t in titles if t.startswith(root + "/"))
    if links != children:
        raise SystemExit(f"前缀清单与索引页链接不一致：{children} vs {links}")
    return root, children


def revisions(titles: list[str], dry_run: bool = False) -> dict[str, dict]:
    data = _call({"action": "query", "prop": "revisions|info",
                  "rvslots": "main", "rvprop": "ids|timestamp|size",
                  "titles": "|".join(titles)}, "revisions", dry_run)
    out: dict[str, dict] = {}
    for page in ((data.get("query") or {}).get("pages") or []):
        if "missing" in page:
            raise SystemExit(f"页面不存在：{page.get('title')}")
        rev = (page.get("revisions") or [{}])[0]
        out[page["title"]] = {
            "url": "https://en.wikisource.org/wiki/"
                   + urllib.parse.quote(page["title"].replace(" ", "_"), safe="/:"),
            "revision": int(rev.get("revid") or 0),
            "timestamp": rev.get("timestamp") or "",
            "size": rev.get("size"),
            "pageid": page.get("pageid"),
        }
    return out


def card_pages() -> dict[str, dict]:
    """牌 → 页面坐标。粗到「页 + 章节 + 页内条目」，但每一层都是页面上真有的字符串。"""
    out: dict[str, dict] = {}
    for suit_cn, suit_en in SUITS_EN.items():
        for rank_cn, rank_en in RANKS_EN.items():
            out[f"{suit_cn}{rank_cn}"] = {
                "page": PART3, "section": SECTION_MINORS,
                "locator": f"THE SUIT OF {suit_en} › {rank_en}", "label": rank_en,
            }
    for card_cn, label in MAJORS_EN.items():
        out[card_cn] = {"page": PART3, "section": SECTION_MAJORS,
                        "locator": label, "label": label}
    if len(out) != 78:
        raise SystemExit(f"牌表不是 78 张：{len(out)}")
    return out


def _plain_text(wiki_html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", wiki_html, flags=re.S)
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\u00a0\u200b]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text)


def verify(pages: dict[str, dict], cards: dict[str, dict]) -> None:
    """回每个页面上逐条核对：章节标记与标题、花色小标题、每张牌的条目名。"""
    texts: dict[str, str] = {}
    for title in pages:
        tag = "text-part" + title.rsplit("Part ", 1)[-1] if "Part " in title else \
            "text-" + title.rsplit("/", 1)[-1].lower()
        data = _call({"action": "parse", "page": title, "prop": "text",
                      "disablelimitreport": "1"}, tag)
        text = _plain_text((data.get("parse") or {}).get("text") or "")
        texts[title] = text
        SCRATCH.mkdir(parents=True, exist_ok=True)
        (SCRATCH / f"{tag}-plain.txt").write_text(text, encoding="utf-8")

    missing: list[str] = []
    for title, pairs in EXPECTED_SECTIONS.items():
        text = texts.get(title, "")
        for marker, heading in pairs:
            if marker and marker not in text:
                missing.append(f"{title} 缺标记 {marker}")
            if heading not in text:
                missing.append(f"{title} 缺标题 {heading}")
    if missing:
        raise SystemExit(f"页面上找不到这些结构（映射是猜的？）：{missing}")

    part3 = texts[PART3]
    missing = [s for s in SUIT_SECTIONS if s not in part3]
    labels = {c["label"] for c in cards.values() if c["page"] == PART3}
    missing += [f"条目 {lab}" for lab in sorted(labels) if lab not in part3]
    if missing:
        raise SystemExit(f"Part III 上找不到这些花色/牌名：{missing}")
    print(f"  ✓ 6 个页面逐条核对通过：Part III 花色 {len(SUIT_SECTIONS)} 组、"
          f"逐牌条目 {len(labels)} 个；§ 标记 {sum(len(v) for v in EXPECTED_SECTIONS.values())} 条")


def main() -> int:
    ap = argparse.ArgumentParser(description="抓 PKT 1911 在维基文库的页面坐标")
    ap.add_argument("--verify", action="store_true", help="额外回页面核对章节与牌名")
    ap.add_argument("--dry-run", action="store_true", help="只打印请求，不写文件")
    args = ap.parse_args()

    root, children = discover(args.dry_run)
    if args.dry_run:
        return 0
    titles = [root] + children
    got = revisions(titles)
    if len(got) != len(titles):
        raise SystemExit(f"少了页面：要 {len(titles)}，拿到 {len(got)}")
    cards = card_pages()
    if args.verify:
        verify(got, cards)

    payload = {
        "book": "The Pictorial Key to the Tarot",
        "author": "Arthur Edward Waite",
        "edition": "1911 英文初版，维基文库电子本，未与影印本对校",
        "collation": "電子本",
        "license": "public domain（作者 1942 年去世）；维基文库页面与转写为 CC BY-SA",
        "source_url": "https://en.wikisource.org/wiki/The_Pictorial_Key_to_the_Tarot",
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fetched_by": "_tools/fetch_waite_revisions.py",
        "house_style": "维基文库索引页与各分页页首自述年份为 1910/1922（见 pages 里的 page_year）；"
                       "本仓文件按 1911 年英文版记，口径不一致时以页面的 revision/timestamp 为准",
        "pages": {
            title: {
                **got[title],
                "page_year": "1910/1922" if title != root else "1910",
                "role": "index" if title == root else "part",
                "sections": [" ".join(p for p in pair if p)
                             for pair in EXPECTED_SECTIONS.get(title, [])],
            }
            for title in titles
        },
        "card_pages": cards,
        "notes": [
            "小阿卡纳 56 张的占卜义在 Part III §2「THE LESSER ARCANA」，四花色各一节；"
            "大阿卡纳 22 张在 Part III §3「THE GREATER ARCANA AND THEIR DIVINATORY MEANINGS」，"
            "条目为 1–21 加上排在 21 之后的 Zero。",
            "Part II 是内在象征（§2 逐个大牌讲画面与含义），不是逐牌占卜义；"
            "本文件的 card_pages 只指 Part III，Part II 作为大牌的象征层补充在 meanings.py 里说明。",
            "Part I 是牌面图像解说，Preface / Bibliography 不含牌义。",
            "映射粗到「页 + 章节 + 页内条目」：同一页内每张牌各有自己的条目，"
            "所以'这张牌有原典依据'不等于'整页都能当依据'。",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"写出 {OUT.relative_to(ROOT)}：{len(got)} 个页面 / {len(cards)} 张牌")
    for title in titles:
        meta = got[title]
        print(f"  rev {meta['revision']:>9}  {meta['timestamp']}  {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
