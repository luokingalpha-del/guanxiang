"""把八字原典索引写进 `engine/knowledge/data/canon/`（P4-3 的一半）。

跑法：
    .\\_tools\\python311\\python.exe _tools\\build_bazi_index.py

它做三件事，顺序不能反：

1. **先从快照里验引文**：每条 `quote` 必须在对应卷的纯文本快照里 `in` 到（空白归一后）。
   验不过就中止写入——"先在索引里记一句，再让测试去发现快照里没有"是本项目最讨厌的顺序。
2. 算 `sha256`（`canon.quote_sha256`），与 `verify_entry()` 用同一个口径。
3. 写索引：书级元数据（`edition` / `collation` / `lineage` / `source_url` / `retrieved_at`）
   取自抓取日志 `_tools/_scratch/bazi/revisions.json`，**revision 就是那里的 revid**。

   **`retrieved_at` 与 `fetched_at` 是两件事**（2026-12-01 统一口径，此前 P4 把两者混用）：
   - `retrieved_at` = **该版本自己的时间**（维基的 revid 时间戳；影印本取扫描件上传日期）。
     这是读者要的"我引的是哪一版"，也是 `revision` 的时间侧证据。
   - `fetched_at` = **我们取件的时刻**（`urlopen` 落盘那一下），只在日志/书级元数据里留档。

   统一的原因：P5-2/P5-3 两批按 `docs/63 §2-3` 写版本时间戳，而 P4 的三份索引写的是抓取时刻，
   于是同一个字段名在同一个目录里出现两种语义。`LICENSE-CANON.md` 当时写的也是"抓取时刻"。
   现在两边分开，谁也不会再"顺手改成另一种"。**注意 `revision_timestamp` 不允许缺**：
   缺了就直接报错，不许静默退回 `fetched_at`（那就又混回去了）。

`ENTRIES` 里的引文是**逐字摘自快照**的短句（≤300 字），不是转述、不是拼接、不是意译。
改字会让 `tests/test_knowledge_canon_link.py` 直接红——那是故意的。
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.knowledge import canon, sources  # noqa: E402
from engine.knowledge.schema import COLLATION_ELECTRONIC  # noqa: E402

SCRATCH = ROOT / "_tools" / "_scratch" / "bazi"
LOG = SCRATCH / "revisions.json"
EDITION = sources.EDITION_BY_COLLATION[COLLATION_ELECTRONIC]

BOOKS = {
    "三命通會": {
        "page": "三命通會",
        "lineage": "三命通會系",
        "notes": "明·萬民英輯。維基文庫按卷分頁（卷一…卷九），本文件只收了本次核過的卷。",
    },
    "淵海子平": {
        "page": "淵海子平",
        "lineage": "子平系",
        "notes": "宋元子平派編集，維基文庫單頁（本索引記作「全書」）。",
    },
}

# (书名, 段落定位键, 快照卷名, 引文)——引文逐字摘自快照
ENTRIES: list[tuple[str, str, str, str]] = [
    ("三命通會", "卷五·论正官", "卷五",
     "正官者，乃甲见辛、乙见庚之例。阴阳配合，相制有用，成其道也。"
     "故正官为六格之首，止许一位，多则不宜。"),
    ("三命通會", "卷五·论偏官", "卷五",
     "譬小人多凶暴，无忌惮，若无礼法控制之，不惩不戒，必伤其主，"
     "故有制谓之偏官，无制谓之七煞。"),
    ("三命通會", "卷六·魁罡", "卷六",
     "经云：魁罡聚众，发福非常，主为人性格聪明，文章振发，临事果断，秉权好杀。"),
    ("淵海子平", "全書·正官论", "全書",
     "既用提纲作正官，年时支干位，或有一偏官便杂矣！不可不仔细以轻重推测也。"),
    ("淵海子平", "全書·论七杀", "全書",
     "身旺有气为偏官，身弱无制为七杀。"),
    ("淵海子平", "全書·论魁罡", "全書",
     "主人性格聪明、文章振发、临事有断，惟是好杀。"),

    # ── 卷二（刑冲合会）：本批新增 5 段。取句一律"段内连续"，不跨空行 ──────────
    # 卷二/卷三的快照是**简体**电子本，并有讹字（如「已」代「巳」）；键与引文
    # 一律照抄快照用字，不做"统一"，否则 sha256 与 `in` 校验都会对不上。
    ("三命通會", "卷二·论十干合", "卷二",
     "夫合者，乃和谐之义，如阳见阳，二阳相竞则为克，阴见阴，二阴不足则为克，"
     "唯阴见阳，阳见阴为合，亦如男女相合而成夫妇之道。"),
    ("三命通會", "卷二·论支元六合", "卷二",
     "夫合者，和也，乃阴阳相和，其气自合。子寅辰午申戌六者为阳，"
     "丑卯已未酉亥六者为阴，是以一阴一阳和而谓之合。"),
    ("三命通會", "卷二·论支元三合", "卷二",
     "如申子辰，申乃子之母，辰乃子之子，申乃水生，子乃水旺。辰乃水气，生即产，"
     "旺即成，库即收，有生有成有收，万物得始得终，乃自然之理，故申子辰为水局。"
     "若三字缺一则化不成局，不可以三合化局论。"),
    ("三命通會", "卷二·论六害", "卷二",
     "因昼夜阴阳之气感而六合。因六合而生六害，因六害而忌昼夜阴阳之气。"
     "六害者，十二支凌战之辰也。"),
    ("三命通會", "卷二·论三刑", "卷二",
     "《阴符经》曰：恩生于害，害生于恩；三刑生于二合，亦如六害生于六合之义。"
     "如申子辰三合加寅卯辰三位，则申刑寅，子刑卯，辰见辰自刑；"
     "寅午戌加巳午未，则寅巳，午见午自刑，戌刑未；"
     "巳酉丑加申酉戌，则巳刑申，酉见酉自刑，丑刑戌；"
     "亥卯未加亥子丑，则亥见亥自刑，卯刑子，未刑丑。合中生刑，犹人夫妇相合而反致刑伤。"),

    # ── 卷三（神煞）：本批新增 4 段。四段都自带该星的查法/位置，不是顺口一提 ────
    ("三命通會", "卷三·论十干禄", "卷三",
     "所以甲禄寅，乙禄卯，庚禄申，辛禄酉，壬禄亥，癸禄子，丙禄已，丁禄午，"
     "戊寄已，已寄午，谓已午乃火旺之乡，子随母得禄之义。"),
    ("三命通會", "卷三·论金舆", "卷三",
     "金者，贵之义也，譬之君子居官得禄，须坐车以载之。故金舆常居禄前二辰，"
     "如甲子人禄在寅，辰为金舆是也。"),
    ("三命通會", "卷三·论太极贵", "卷三",
     "太极者，太初也，始也，物造于初为太极，成也，收也，物有所归曰极。"
     "造化始终相保，乃曰太极贵也。甲乙木先造乎子，坎水助而生，后终乎午，离火焚而死。"
     "丙丁火先喜出乎震，卯也，后喜藏乎兑，酉也。庚辛金得寅，乃金生乎艮，见亥乃金庙乎乾。"
     "壬癸水先得则生，后得巳而纳。经曰：“地陷东南，四渎俱流巽位，皆有始有终之意。”"
     "戊己，土也，喜生乎申，得辰戌丑未为正库。"),
    ("三命通會", "卷三·论天月德", "卷三",
     "月德者，乃三合所照之方，日月会合之辰，申子辰会酉出，庚入垣于壬；"
     "亥卯未会干出，丙入垣于甲；寅午戌会卯出，甲入垣于丙；"
     "巳酉丑会子出，壬入垣于庚，故壬甲丙癸谓之月德"),

    # ── 术语表用的 6 段（P4 回填轮）：行首的【论X】就是原书小标题 ───────────────
    # 这 6 段是给"术语挂载率"（K5）用的：每个词条要指到一段**定义这句话本身**的原典，
    # 而不是指向某个论断段。所以取句都停在"定义讲完"的地方，后面接判词的一概不取。
    ("三命通會", "卷二·论冲击", "卷二",
     "地支取七位为冲，犹天干取七位为煞之义。如子午对冲，子至午七数，"
     "甲逢庚为煞，甲至庚七数。数中六则合，七则过，故相冲击为煞也。"
     "相冲者，十二支战击之神，大概为凶。然有为福之甚者，乃冲处相生。"),
    ("三命通會", "卷二·论将星华盖", "卷二",
     "将星者，如将札中军也，故以三合中位谓之将星；化盖者，喻如宝盖，天有此星，"
     "其形如盖，常覆乎大帝之座，故以三合底处得库谓之华盖。"),
    ("三命通會", "卷三·论驿马", "卷三",
     "所谓驿马者，乃先天三合数也，先天寅七、午九、戌五，合数二十有一，"
     "故自子顺至申，凡二十有一而为火局之驿马。亥卯未之数，四、六与八合为十八，"
     "故自子顺至巳，凡十八而为木局之驿马。木、火，阳局也，从子一阳顺行。"
     "金、水、阴局也，从午一阴逆行，甲子辰之数，七、九与五合，为二十有一，"
     "故自午逆至寅，凡二十有一，而为水局之驿马。巳酉丑之数，四、六与八合为十八，"
     "故自午至亥，凡十有八，而为金局之驿马。此法之所由立也。"),
    ("三命通會", "卷三·论天乙贵人", "卷三",
     "天乙者，乃天上之神，在紫微垣、阊阖门外，与太乙并列，事天皇大帝，下游三辰，"
     "家在己丑斗牛之次，出乎己未井鬼之舍，执玉衡较量天人之事，名曰在乙也。"
     "其神最尊贵，所至之处，一切凶煞隐然而避。"),
    ("三命通會", "卷三·论空亡", "卷三",
     "空对实、亡对有言。《神白经》云：“空亡空亡几多般，十干不到作空看。”"
     "《洞玄经》云：“遁穷而亡生。”故以甲旬尽处曰空亡，盖有是位而无禄，曰空；"
     "有支而无干，曰亡。如甲子的遁至酉而十干足，所以无戌亥，余五干例见，是为空亡。"
     "然空而有实，亡而有存，所以未可便为凶论。"),
    ("三命通會", "卷三·论孤辰寡宿", "卷三",
     "先贤有云：老而无夫曰寡，幼而无父曰孤，此其义也。辰谓星辰，宿谓星宿，指其神也。"
     "人命犯此星辰，则孤寡如是。如亥子丑逐方三位，进前一辰见寅为孤，退后一辰见戌为寡。"
     "又过角为孤，退角为寡。其余三方皆依此推。乃阴阳惆怅之义。"),

    # ── P5-1 存量"口诀档"条目改挂原典时要用的 2 段 ────────────────────────────
    # 这两段此前没有键：天德与月德同在一篇【论天月德】里，月德已有键（术语用），
    # 天德没有自己的键；桃花与咸池在子平里同指一星，段落标题叫【论咸池】。
    # 键名带括注是为了让"同一篇里取两段"这件事在键上就看得出，不必翻引文才明白。
    ("三命通會", "卷三·论天月德（天德）", "卷三",
     "天德者，谓周天有三百六十五度二十五分半，除十二宫分野，每宫各占三十度，共计三百六十度，"
     "外有五度二十五分半，散在十二佐宫甲、庚、丙、壬、乙、辛、丁、癸、乾、坤、艮、巽，"
     "谓之神藏煞没。每宫各得四十四分，所以子午卯酉中有甲庚丙壬，辰戌丑未中有乙辛丁癸，"
     "寅申巳亥中有乾坤艮巽，此十二位宫，能回凶作善，乃曰天德也。"),
    ("三命通會", "卷二·论咸池", "卷二",
     "《淮南子》曰：“日出扶桑，入于咸池。”故五行沐浴之地，名咸池。是取日人之义，"
     "万物暗昧之时。寅午戌卯、已酉丑午、申子辰酉、亥卯未子即长生第二位沐浴之宫是也。"
     "一名败神，一名桃花煞"),
]


def _page_url(page: str) -> str:
    """页面 URL 用**原文**（不百分号编码）写进索引。

    MediaWiki API 返回的是 `%E4%B8%89%E5%91%BD…` 那种编码形式，直接落盘会让索引里
    出现两种写法的同一个 URL（`ziwei-quanshu.json` 是人手写的原形，`sanming-tonghui.json`
    曾是编码形），人在 review 时根本认不出这两条指的是同一卷。
    读的时候统一走 `canon.page_url()`（unquote），所以这里存可读形才是主形态。
    """
    return "https://zh.wikisource.org/wiki/" + page.replace(" ", "_")


def main() -> int:
    log = json.loads(LOG.read_text(encoding="utf-8"))
    by_book: dict[str, dict] = {}
    problems: list[str] = []

    for book, key, juan, quote in ENTRIES:
        meta = BOOKS[book]
        page = f"{meta['page']}/{juan}" if meta["page"] != "淵海子平" else meta["page"]
        record = log.get(page)
        if not record:
            problems.append(f"{book}/{key}：抓取日志里没有 {page}")
            continue
        if not str(record.get("revision_timestamp") or "").strip():
            # 不许退回 fetched_at：那会让"该版本的时间"与"我们取件的时刻"重新混成一个字段，
            # 而这两者在索引里必须可分辨（见文件头第 3 条）。补法：重跑
            # `_tools/_scratch/page_ts.py` 把 revid 时间戳写回日志。
            problems.append(f"{book}/{key}：日志里 {page} 缺 revision_timestamp"
                            "（retrieved_at 要的是版本时间，不是取件时刻）")
            continue
        snapshot = canon.read_snapshot(book, record["juan"])
        if not snapshot:
            problems.append(f"{book}/{key}：快照 {canon.snapshot_path(book, record['juan'])} 不存在")
            continue
        if canon._normalize(quote) not in canon._normalize(snapshot):   # noqa: SLF001
            problems.append(f"{book}/{key}：引文在 {record['juan']} 快照里找不到（逐字核不过）")
            continue
        if len(quote) > 300:
            problems.append(f"{book}/{key}：引文 {len(quote)} 字超过 300")
            continue
        book_entry = by_book.setdefault(book, {
            "book": book,
            "slug": canon.book_slug(book),
            "edition": EDITION,
            "collation": COLLATION_ELECTRONIC,
            "lineage": meta["lineage"],
            "source_url": _page_url(meta["page"]),
            "retrieved_at": record["revision_timestamp"],
            "fetched_at": record["fetched_at"],
            "notes": meta["notes"],
            "entries": {},
        })
        book_entry["entries"][key] = {
            "juan": record["juan"],
            "url": _page_url(page),
            "revision": record["revid"],
            "retrieved_at": record["revision_timestamp"],
            "quote": quote,
            "sha256": canon.quote_sha256(quote),
        }

    if problems:
        print("引文核不过，未写入任何索引：")
        for line in problems:
            print("  -", line)
        return 1

    for book, data in by_book.items():
        # 书级 `retrieved_at` 取各卷版本的**最晚**一个：这本书里最"新"的那一版就是这个数，
        # 写成"第一条碰到的记录"会让结果依赖 ENTRIES 的顺序（改一行顺序就漂，没人看得出为什么）。
        data["retrieved_at"] = max(entry["retrieved_at"] for entry in data["entries"].values())
        path = canon.index_path(book)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
        print(f"[ok] {book} -> {path.relative_to(ROOT)}（{len(data['entries'])} 条）")
        for key, entry in data["entries"].items():
            print(f"     {key}  revid={entry['revision']}  sha={entry['sha256'][:12]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
