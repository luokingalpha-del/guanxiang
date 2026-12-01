"""把《梅花易數》原典索引写进 `engine/knowledge/data/canon/meihua-yishu.json`（P5-3）。

跑法：
    .\\_tools\\python311\\python.exe _tools\\build_meihua_index.py

## 为什么是这本书

本项目的"卦"板块此前只有**文本层**坐标（`engine/gua/data/yijing.json` 里 64 卦逐卦
`url`/`revision` 齐全），但**读法层一条落点都没有**：怎么取体用、互卦变卦怎么排、
卦气旺衰怎么定，仓库里没有任何原典依据。梅花易數三卷就是这块唯一的原著来源，
所以这批只做"底本 + 索引"，条目怎么接进依据状态机是 P5-5 的事。

## 顺序（不能反）

1. **先从快照里验引文**：每条 `quote` 必须在对应卷的快照里 `in` 到（空白归一后），
   且 ≤300 字。验不过就中止写入——"先在索引里记一句，再让测试去发现快照里没有"
   是本项目最讨厌的顺序。
2. 算 `sha256`（`canon.quote_sha256`），与 `verify_entry()` 同一口径。
3. 写索引。`revision` / `retrieved_at` **从抓取日志 `_tools/_scratch/meihua/revisions.json`
   读**（那是落盘的 API 响应记录），一个字都不手写。

## `retrieved_at` 用的是"该版本的时间戳"，不是抓取时刻

这是本批与 `_tools/build_bazi_index.py` **唯一的口径差异**，故意的：
`docs/63 §2-3` 给 `engine/gua/data/yijing.json` 64 卦定的是"`retrieved_at` 是该版本的
时间戳"，本批的任务书也这么要求；八字那支写的是 `fetched_at`。两边不一致时按
docs/63 的口径走，理由是可复算：有版本时间戳就能据 `revision` 重取同一版并核对，
而"抓取时刻"只能证明我们某天访问过。抓取时刻仍留在日志的 `fetched_at` 里。
注意三卷的版本时间差得很远（卷二/卷三是 2018 年的版本），所以两者在本书里
**必然不同**——测试里专门有一条盯这个。

## 键名与卷次

键形如 `卷一·<小节名>`，小节名取快照里的 `【…】`（原书三级标题），一字不差。
复核器（`_tools/verify_canon_index.py`）会查"键前缀 == juan"，所以键与卷是同一件事。
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.knowledge import canon, sources  # noqa: E402
from engine.knowledge.schema import COLLATION_ELECTRONIC, QUOTE_LIMIT  # noqa: E402

BOOK = "梅花易數"
SCRATCH = ROOT / "_tools" / "_scratch" / "meihua"
LOG = SCRATCH / "revisions.json"
EDITION = sources.EDITION_BY_COLLATION[COLLATION_ELECTRONIC]
LINEAGE = "梅花易數系"
PAGE = "梅花易數"

NOTES = (
    "旧题宋·邵雍（康節）撰，实为后世辑本；維基文庫按卷分三页（卷一…卷三）。"
    "三卷版本时间不同（卷一近改，卷二/卷三为 2018 年版本），故每条各记各的 "
    "retrieved_at。原文有讹字/异体字照录：如卷三〈變卦式八則〉「澤山鹹」（通作「咸」）、"
    "「複」通「復」、卷二「體党多」「洩氣」、卷一「離火旺于夏」（「于」不作「於」）。"
)

# 卷名 → 维基文库页名（页名由 allpages?apprefix=梅花易數 实测，无重定向）
PAGE_BY_JUAN: dict[str, str] = {
    "卷一": "梅花易數/卷一",
    "卷二": "梅花易數/卷二",
    "卷三": "梅花易數/卷三",
}

# (键, 卷, 引文)——引文逐字摘自快照，段内连续，不跨空行
ENTRIES: list[tuple[str, str, str]] = [
    # ── 卷一：象數（卦气 / 互卦 / 起卦） ──────────────────────────────────────
    ("卷一·卦氣旺", "卷一",
     "震、巽木旺於春，離火旺于夏，乾、兌金旺於秋，坎水旺於冬，坤、艮土旺於辰戌丑未月。"),
    ("卷一·互卦起例", "卷一",
     "互卦只用八卦，不必取六十四卦名。互卦以重卦去了初爻及第六爻，以中間四爻分作兩卦，"
     "看得何卦。"),
    ("卷一·年月日時起例", "卷一",
     "年月日為上卦。年月日加時總數為下卦。又以年月日時總數取爻。如子年一數，丑年二數，"
     "直至亥年十二數。月如正月一數，直至十二月，亦作十二數。日數如初一一數，直至三十日，"
     "為三十數。以上年月日共計幾數，以八除之，以餘數作卦。如子時一數直至亥時十二數，"
     "就將年月日數加時之數，總計幾數，以八除之，餘數作下卦；以六除，餘數作動爻。"),

    # ── 卷二：體用（总诀 / 断卦次序 / 三要 / 十应） ────────────────────────────
    ("卷二·占卜總決", "卷二",
     "次看卦之體用，以論五行生克。體用即動靜之說。體為主，用為事。"
     "應用生及比和，則吉；體生用及克體，則不吉。"),
    ("卷二·體用總訣", "卷二",
     "體用雲者，如易卦具卜筮之道，則易卦為體，以卜筮用之，此所謂體用者，"
     "借體用二字以寓動靜之卦，以分主客之兆，以為占例之準則也。大抵體用之說，體卦為主，"
     "用卦為事，互卦為事之中間，刻應變卦為事之終。應體之卦氣宜盛不宜衰。"
     "盛者如春震、巽、秋乾、兌，夏離，冬坎，四季之月坤、艮是也。"
     "衰者，春坤、艮，秋震、巽，夏乾兌，冬離，四季之月坎是也。"),
    ("卷二·三要靈應篇", "卷二",
     "三要者，運耳、目、心三者之要也。靈應者，靈妙而應驗也。夫耳之於聽，目之於視，"
     "心之於思，三者為人一身之要，而萬物之理不出於視聽之外。占決之際，寂聞澄慮，"
     "靜觀萬物，而聽其音，知吉凶，見其形，知善惡，察其理，知禍福，皆可為占卜之驗。"
     "如穀之應聲，如影之隨形，灼然可見也。其理出於《周易》「遠取諸物，近取諸身」之法。"),
    ("卷二·十應奧論", "卷二",
     "十應固出於三要，而妙乎三要。但以耳目所得，如見吉兆而終須吉，若逢凶讖不免乎凶，"
     "理之自然也。然以此而遇吉凶，亦有未然者也。黃金白銀，為世之寶，三要得之，必以為祥。"
     "十應之決，遇金有不吉者，利刃銳兵，世謂兇器，三要得之，亦以為凶；"
     "十應之說，遇兵刃反有吉者。又若占產見少男，三要得之為生子之喜，十應見少男則凶。"
     "占病遇棺，三要占之必死；十應以為有生意。例多若此，是占卜物者，不可無應也。"),

    # ── 卷三：斷占（取体用 / 互变 / 生克轻重 / 旺衰 / 应期） ──────────────────
    ("卷三·變卦式八則", "卷三",
     "體用於變爻，作動靜取之。動者為用，靜者為體。"),
    ("卷三·體用互變之訣", "卷三",
     "大凡占卜，以體為其主，互用變皆為應。卦用最緊，互次之，變卦又次之。"
     "故曰用為占之即應，互為中間之應，變為事占之終應。然互卦則分其有體之互，有用之互。"
     "如體在上，則上互為體之互，下互為用之互，體卦在下，則下互為體之互，上互為用之互。"
     "體互最緊，用互次之。"),
    # 这一段原文 497 字，只取"真生真克"的起手三句（段内连续，不跨段）
    ("卷三·體用生克之訣", "卷三",
     "占卦即以卦分體用互變，即以五行之理斷其吉凶。然生克之理，於內卦體用互變，"
     "一定之生克。若外卦，則須明其真生真克之五行，以分輕重，則禍福立應。何也？"
     "假如乾、兌之金為體，見火則克，然有真火之體，有火之形色。真火能克金，形色則不能克。"),
    ("卷三·體用衰旺之訣", "卷三",
     "凡體卦宜乘旺，克體之卦宜衰。蓋體卦之氣，如春木、夏火、秋金、冬水、四季之月土，"
     "此得令之卦，乘旺之氣，雖有他卦克之，亦無大害。用互變卦，乘旺皆吉，"
     "但不要克體之卦氣旺。而體卦氣衰是不吉之占。占者有此，若問病必死，問訟必敗。"
     "若非問訟與病而常占，則防有官病之事。末臨其期，在於克體卦氣之月日也。"
     "若卦體旺而複有生體之卦，吉事之來，可刻期而至矣。若內卦外卦有生體者，"
     "體卦雖衰，亦無大害也。內外並也生體，雖體之卦黨多，皆是衰卦，終不吉也。"
     "故體用之卦，必須詳其盛衰也。"),
    ("卷三·占卦訣", "卷三",
     "又如占卦問吉事，則看卦中有生體之卦，則吉事應之必速。便看生體之卦，"
     "於八卦時序類決其日時。如生體是用卦，則事即成。生體是互卦，則漸成。"
     "生體是變卦，則稍遲耳。若有生體之卦，又有克體之卦，則事有阻節，好中不足產。"
     "便看克體卦氣阻於幾日，若乾克體，阻一日，兌克體，阻二日之類推之。"
     "如占吉事，無生體之卦，有克體之卦，則事不諧矣。無克體之卦。則吉事必可成就矣。"),
]


def page_url(page: str) -> str:
    """页面 URL 存**原文**（不百分号编码）：读的时候统一走 `canon.page_url()`。"""
    return "https://zh.wikisource.org/wiki/" + page.replace(" ", "_")


def load_log() -> dict:
    return json.loads(LOG.read_text(encoding="utf-8"))


def build(entries: list[tuple[str, str, str]] | None = None,
          log: dict | None = None) -> tuple[dict, list[str]]:
    """返回 (索引文档, 问题列表)。空问题列表＝可写。

    `entries` / `log` 只为测试与反证留出口（传一份改过的声明进同一条代码路径），
    生产路径永远用模块级 `ENTRIES` 与落盘的 `LOG`。
    """
    rows = ENTRIES if entries is None else entries
    record = load_log() if log is None else log
    problems: list[str] = []
    built: dict[str, dict] = {}
    timestamps: list[str] = []

    for key, juan, quote in rows:
        if not key.startswith(f"{juan}·"):
            problems.append(f"{key}：键前缀与 juan={juan} 不一致（键即定位）")
            continue
        if key in built:
            problems.append(f"{key}：键重复，索引是 dict，后一条会静默盖掉前一条")
            continue
        page = PAGE_BY_JUAN.get(juan)
        if not page:
            problems.append(f"{key}：卷名 {juan!r} 不在 PAGE_BY_JUAN 里")
            continue
        fetched = record.get(page)
        if not fetched:
            problems.append(f"{key}：抓取日志里没有 {page}（先跑 fetch_meihua_canon.py）")
            continue

        snapshot = canon.read_snapshot(BOOK, juan)
        if not snapshot:
            problems.append(f"{key}：快照 {canon.snapshot_path(BOOK, juan).name} 不存在")
            continue
        # 快照没被事后改过：与抓取日志里记的摘要对一遍（改了快照而没重抓，这里先红）
        actual = hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
        if fetched.get("snapshot_sha256") and actual != fetched["snapshot_sha256"]:
            problems.append(f"{juan}：快照摘要与抓取日志不一致（快照在抓取后被改过）")
            continue
        if canon._normalize(quote) not in canon._normalize(snapshot):   # noqa: SLF001
            problems.append(f"{key}：引文在 {juan} 快照里找不到（逐字核不过）")
            continue
        # 键名后半截必须是快照里真有的小节标题。没有这一条，"键"只被检查了前缀，
        # 编一个小节名（引文却抄自别处）能一路过关——而键就是定位。
        section = key.split("·", 1)[1]
        if f"【{section}】" not in snapshot:
            problems.append(f"{key}：{juan} 快照里没有【{section}】这个小节标题（编造的键？）")
            continue
        if len(quote) > QUOTE_LIMIT:
            problems.append(f"{key}：引文 {len(quote)} 字超过 {QUOTE_LIMIT}")
            continue
        if not str(fetched.get("revid") or "").isdigit():
            problems.append(f"{key}：日志里 {page} 的 revid 不是正整数：{fetched.get('revid')!r}")
            continue
        if not str(fetched.get("timestamp") or "").endswith("Z"):
            problems.append(f"{key}：日志里 {page} 的 timestamp 不是 ISO Z："
                            f"{fetched.get('timestamp')!r}")
            continue

        timestamps.append(fetched["timestamp"])
        built[key] = {
            "juan": juan,
            "url": page_url(page),
            "revision": int(fetched["revid"]),
            "retrieved_at": fetched["timestamp"],   # 版本时间戳，不是抓取时刻
            "quote": quote,
            "sha256": canon.quote_sha256(quote),
        }

    if problems:
        return {}, problems

    document = {
        "book": BOOK,
        "slug": canon.book_slug(BOOK),
        "edition": EDITION,
        "collation": COLLATION_ELECTRONIC,
        "lineage": LINEAGE,
        "source_url": page_url(PAGE),
        # 书级 retrieved_at 取本次核过的三卷里**最晚**一版的版本时间戳；
        # 逐条的真实坐标在 entries[*].retrieved_at 里。
        "retrieved_at": max(timestamps),
        "notes": NOTES,
        "entries": built,
    }
    return document, []


def render(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def main() -> int:
    document, problems = build()
    if problems:
        print("引文核不过，未写入任何索引：")
        for line in problems:
            print("  -", line)
        return 1

    path = canon.index_path(BOOK)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(document), encoding="utf-8", newline="\n")
    print(f"[ok] {BOOK} -> {path.relative_to(ROOT)}（{len(document['entries'])} 条）")
    for key, entry in document["entries"].items():
        print(f"     {key}  卷={entry['juan']} revid={entry['revision']} "
              f"{len(entry['quote'])}字 sha={entry['sha256'][:12]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
