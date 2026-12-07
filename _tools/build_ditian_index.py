"""把《滴天髓》原典索引写进 `engine/knowledge/data/canon/ditiansui.json`（P5-2 的一半）。

跑法：
    .\\_tools\\python311\\python.exe _tools\\build_ditian_index.py

与 `_tools/build_bazi_index.py` 同一套顺序，不能反：

1. **先从快照里验引文**：每条 `quote` 必须在对应篇的纯文本快照里 `in` 到（空白归一后），
   且 ≤ 300 字、键前缀与 `juan` 一致。验不过就中止写入——"先在索引里记一句，再让测试
   去发现快照里没有"是本项目最讨厌的顺序。
2. 算 `sha256`（`canon.quote_sha256`），与 `verify_entry()` 用同一个口径。
3. 写索引：`revision` / 版本时间**只从落盘的 API 响应**（`_tools/_scratch/ditiansui/api/*.json`）
   里读，并与抓取日志 `_tools/_scratch/ditiansui/revisions.json` 逐字段对一遍——
   两边不一致就中止（那是"有人手改过日志"或"日志与原始响应不同源"的信号）。

## `retrieved_at` 的口径（与 P4 那三本不同，故意的）

四件套里的 `retrieved_at` 是**该版本的时间戳**，不是抓取时刻：
`api/*.json` 里每条 revision 自带 `timestamp`（维基文库记录"这一版是什么时候保存的"），
本文件把它原样写进 `retrieved_at`。抓取时刻另存 `revisions.json.fetched_at` 与
`fetch_log.json`，需要"什么时候抓的"时去那里查，两者不混用。

书级 `retrieved_at` 记的是**总目页**（`滴天髓`，42 篇的入口）那一版的时间；
每条 entry 的 `retrieved_at` 才是它自己那一篇的时间。同一本书不可能只有一个版本时间，
所以 book 级这个值只在"这本书的总目是哪一版"这个意义上成立——`notes` 里写明。

## `lineage` 为什么是「滴天髓系」而不是「子平系」

`lineage` 不是分类标签，是**防自证的判据**：`Citation.validate()` 要求
`corroborated`/`verified` 的来源 lineage 不全同。docs/62 §3 已判定
三命通會 / 淵海子平 / 滴天髓 是**三部独立著作**；若这里写「子平系」，
它就与《淵海子平》同 lineage，两本独立著作反而不能互证——判据被标签拖死。
所以按书立系：三命通會系 / 子平系（淵海子平）/ 滴天髓系。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.knowledge import canon, sources  # noqa: E402
from engine.knowledge.schema import COLLATION_ELECTRONIC, QUOTE_LIMIT  # noqa: E402

BOOK = "滴天髓"
LINEAGE = "滴天髓系"
EDITION = sources.EDITION_BY_COLLATION[COLLATION_ELECTRONIC]
NOTES = (
    "題劉基（劉伯溫）著，清·陳之遴（素庵）輯《滴天髓輯要》。維基文庫按篇分頁："
    "首頁「滴天髓」為總目，下含 /01…/42 共 42 篇（舊記錄寫「30 個子頁」，實測 42）。"
    "本文件只收了本次挑過的 12 篇（健康批补了〈疾病論〉3 段）。書級 retrieved_at 記的是總目頁那一版（revid 見 revisions.json 的 _main），"
    "每條 entry 的 retrieved_at 是該篇那一版的時間戳（不是抓取時刻）；抓取時刻另見 revisions.json.fetched_at。"
)

API_DIR = ROOT / "_tools" / "_scratch" / "ditiansui" / "api"
LOG = ROOT / "_tools" / "_scratch" / "ditiansui" / "revisions.json"


def _page_url(page: str) -> str:
    """页面 URL 用**原文**（不百分号编码）写进索引，理由见 `build_bazi_index._page_url`。"""
    return "https://zh.wikisource.org/wiki/" + page.replace(" ", "_")


# (篇名 = 快照卷名, 键的定位段, 引文)——引文逐字摘自快照，由 _scratch/ditiansui/pick_quotes.py 切片
ENTRIES: list[tuple[str, str, str]] = [
    # ── 旺衰 ────────────────────────────────────────────────────────────────
    # 旺衰的总纲：不是"旺就洩、衰就幫"这么一档，旺中可有衰、衰中可有旺，還有"極"的一档。
    ("衰旺論", "旺則宜洩宜傷",
     "旺則宜洩宜傷，衰則喜幫喜助，子平之理也，然旺中有衰者存，不可損也。衰中有旺者存，"
     "不可益也。旺之極者不可損，以損在其中矣，衰之極者不可益，以在其中矣。"
     "至於所當損者而損之反凶，所當益者而益之反害，此中真機皆能知之，何難於立命之微奧乎。"),
    # 得令：令星＝月令，全篇最直白的一档"得令則吉"，且点明"辨人元用事"才能取格取用。
    ("月令論", "令星乃命之至要",
     "令星，乃命之至要，宜氣象得令者吉，喜神得令者吉，故如人之家宅，支藏之人元，"
     "如寅中戊土丙火甲木，辨其孰為用事，則可以取格，可以取用，故如宅之向也。"),
    # 得地（通根）：本节经文「地生天者，天衰怕沖」，注文把"地支為根、沖則根拔"讲透。
    ("地支論", "地生天者天衰怕沖",
     "如甲子，丙寅，丁卯，己巳，皆支生日，如日主衰弱，而支逄沖，則根拔矣。"),
    # 得勢／眾寡：原书没有"得勢"二字，这一篇讲的就是"勢"（多寡去取），是"势"最硬的原文。
    ("眾寡論", "強眾而敵寡者勢在去其寡",
     "強眾而敵寡者，勢在去其寡，強寡而敵眾者，勢在成乎眾，強寡而敵眾者，喜強而助強者吉，"
     "強眾而敵寡者，惡敵而敵眾者滯也。"),
    # ── 用神 ────────────────────────────────────────────────────────────────
    # 体用的"正法"：日主为体、提纲财官食神为用；日主弱则以帮身制强神者为用。
    ("體用論", "日主為體提綱為用",
     "有以日主為體，提綱之食神財官，皆為我用。日主弱，則提綱有物幫身，以制其強神者，"
     "亦皆為我用。"),
    # 全篇最要紧的一句：體用之用 ≠ 用神之用；用神可二三，重在抑揚輕重。
    ("體用論", "體用之用與用神之別",
     "然體用之用，與用神之用，有分別，若以體用之用為用神，固不可，捨此別求用神亦不可，"
     "只要斟酌體用真確，而取其最要緊者為用神，即二三用神亦得，須抑揚其輕重，"
     "母使有餘不足可也。"),
    # ── 通關 ────────────────────────────────────────────────────────────────
    # 「通關」在这本书里是**篇名下的定义句**：關隔的三种成因 + 通關的三种手段。
    ("通隔論", "關隔與通關",
     "陰陽之氣，欲和合相生，木土而得火，火金而得土，土水而得金，金木而得水，水火而得木，"
     "情本相通，若中間或被間阻，或被刑沖，或被劫占，皆為關隔，如局中及歲運，"
     "得引用會合之神，去其間阻，和其刑沖，制其劫占，乃為通關，關通則滿局皆順遂矣，"
     "豈不歡相得哉。"),
    # 關隔/通關的**机制**落点：合能止冲、合站对边。P5-21 补。
    # 为什么不是挂在〈通隔論〉那条上就够：〈通隔論〉只给「通关」这个名字与三种手段，
    # "合站在谁旁边决定吉凶方向"这一层只在〈戰合論〉里说，两条落点各承担一半。
    ("戰合論", "動局有能合而靜",
     "喜神有能合助之者，以庚為喜神，得乙合而助之，以其化金也，"
     "凶神有能合而去之者，以甲為凶神，得己合而去之，以其化土也，"
     "動局有能合而靜者，如子午相沖，得丑合而靜，生局有能合而成者，"
     "如甲生於亥，得寅合而成，皆宜也，若助其凶神之合，如己為凶神，甲合之，"
     "則助己，以其化土也，絆其喜神之合，如乙為喜神，庚合之，則絆乙，"
     "以其化金也，或丑未為喜神，子午合之，則成閒神，或甲木為忌神，"
     "寅亥合之，則增凶勢，皆不宜也，大率多合則不流通，不奮發，"
     "雖有秀氣，亦不為奇。"),
    # ── 病藥 ────────────────────────────────────────────────────────────────
    # 「有病方為貴／格中如去病，財祿兩相隨」——病藥说的原文落点。
    ("中和論", "有病方為貴",
     "中而且和，子平之要法，雖曰有病方為貴，無傷不是奇，然畢竟云：格中如去病，財祿兩相隨"),
    # ── 順逆 ────────────────────────────────────────────────────────────────
    # 「可順而不可逆」的五个判据：剛柔、源流、勢成、權在一人、二人同心。
    ("順逆論", "可順而不可逆",
     "剛柔之道，可順而不可逆也，源遠流長，可順而不可逆也，其勢已成，可順而不可逆也，"
     "權在一人，可順而不可逆也，二人同心，可順而不可逆也。"),
    # ── 從格 ────────────────────────────────────────────────────────────────
    # 真從的判据（孤弱無氣／絕無生扶／財官強甚）+ 從之後看什麼。
    ("從化論－真", "真從",
     "日主孤弱無氣，天地人三元，絕無一毫生扶之意，財官等強甚，乃為真從也，既從矣，"
     "當論所從之神，如從財則以財為主，財神是木，又看意向，或要火，或要土，"
     "而行運得所者必吉，否則凶，從煞等倣此。"),
    # 假從：有一點暗助就算假；假從行運得地也能富貴，但"其人不能免禍"——凶断，挂条目要写进 counter。
    ("從化論－假", "假從",
     "日主弱矣，財官強矣，不能不從，中有所助者，便假，至於行運，財官得地，雖是假從，"
     "亦可富貴，但其人不能免禍，或心術不端耳。"),
    # ── 疾病（健康批） ──────────────────────────────────────────────────────
    # 这一篇的关键是"经文一句 + 注文一串"：注文才给出脏腑配对与虚实分档，经文只有断语。
    # 所以下面三条的 quote 都是**跨行的连续子串**（经文 + 紧接的注文，中间只隔空行与注文标记
    # `: `），不是拼接不相邻的句子——`canon._normalize` 去空白后仍是快照里的连续一段。
    ("疾病論", "忌神入五臟而病凶",
     "忌神入五臟而病凶。\n\n"
     ": 柱中所忌之神，不制不化，不沖不散，隱伏深固，克人五臟，則其病凶。\n"
     ": 忌木而入土者脾病，忌火而入金則肺病，忌土而入水則腎病，忌金而入木則肝病，"
     "忌水而入火則心病。"),
    # 虚实分档：旺者"有餘之病"、衰者"不足之病"——健康批的"偏旺/偏弱"读法只能挂在这一句上。
    # 注意原文那两处異體/讹字（"貏"）照录不改，改了 sha256 就对不上。
    ("疾病論", "又看虛實",
     "又看虛實，如木入土，土旺者，則脾有餘之病，發於四季月，土衰者，則貏不足之病，"
     "發於春冬月，餘倣此。"),
    # 「不受」：受的一方虚脱，给的一方再足也进不去。健康批那条"一处过、一处虚"的落点。
    ("疾病論", "木不受水者血病",
     "木不受水者血病。\n\n"
     ": 木逄沖而或虛脫，則不受水，必主血病，蓋肝屬木而藏血，不納則病矣。"),
]


def _revision_record(log: dict, juan: str) -> tuple[dict, dict]:
    """从落盘的 API 响应里取这一篇的 (page, revision)，再用抓取日志交叉核一遍。

    为什么非要读原始响应：`revision` 是四件套里最怕手写的一项。日志是我们自己的产物，
    原始响应才是"维基文库当时确实是这么说的"。两边不一致就中止，不做和事佬。
    """
    record = log.get(juan)
    if not record:
        raise SystemExit(f"[FAIL] 抓取日志里没有「{juan}」：先跑 _tools/fetch_ditian_canon.py")
    api_file = API_DIR / (record["page"].replace("/", "_") + ".json")
    if not api_file.is_file():
        raise SystemExit(f"[FAIL] {api_file.name} 不存在：revision 只许从落盘的 API 响应读")
    payload = json.loads(api_file.read_text(encoding="utf-8"))
    page = payload["query"]["pages"][0]
    revision = page["revisions"][0]
    for field, from_api, from_log in (("pageid", page["pageid"], record["pageid"]),
                                      ("revid", revision["revid"], record["revid"]),
                                      ("timestamp", revision["timestamp"],
                                       record["timestamp"])):
        if from_api != from_log:
            raise SystemExit(f"[FAIL] {record['page']} 的 {field} 两边不一致："
                             f"API 响应 {from_api!r}，抓取日志 {from_log!r}")
    return page, revision


def main() -> int:
    log = json.loads(LOG.read_text(encoding="utf-8"))
    entries: dict[str, dict] = {}
    problems: list[str] = []

    for juan, locator, quote in ENTRIES:
        key = f"{juan}·{locator}"
        try:
            page, revision = _revision_record(log, juan)
        except SystemExit as exc:
            problems.append(str(exc))
            continue
        snapshot = canon.read_snapshot(BOOK, juan)
        if not snapshot:
            problems.append(f"{key}：快照 {canon.snapshot_path(BOOK, juan)} 不存在")
            continue
        if canon._normalize(quote) not in canon._normalize(snapshot):   # noqa: SLF001
            problems.append(f"{key}：引文在 {juan} 快照里找不到（逐字核不过）")
            continue
        if len(quote) > QUOTE_LIMIT:
            problems.append(f"{key}：引文 {len(quote)} 字超过 {QUOTE_LIMIT}")
            continue
        if key in entries:
            problems.append(f"{key}：键重复，键即定位，不许两个段落共用一个键")
            continue
        entries[key] = {
            "juan": juan,
            "url": _page_url(page["title"]),
            "revision": revision["revid"],
            "retrieved_at": revision["timestamp"],   # 该版本的时间戳，不是抓取时刻
            "quote": quote,
            "sha256": canon.quote_sha256(quote),
        }

    if problems:
        print("引文/坐标核不过，未写入任何索引：")
        for line in problems:
            print("  -", line)
        return 1

    main_record = log["_main"]
    main_api = json.loads((API_DIR / (BOOK + ".json")).read_text(encoding="utf-8"))
    main_page = main_api["query"]["pages"][0]["revisions"][0]

    document = {
        "book": BOOK,
        "slug": canon.book_slug(BOOK),
        "edition": EDITION,
        "collation": COLLATION_ELECTRONIC,
        "lineage": LINEAGE,
        "source_url": _page_url(BOOK),
        "retrieved_at": main_page["timestamp"],
        "notes": NOTES,
        "entries": entries,
    }
    path = canon.index_path(BOOK)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")

    print(f"[ok] {BOOK} -> {path.relative_to(ROOT)}（{len(entries)} 条）")
    pages = {entry["juan"]: entry["url"].rsplit("/", 1)[1] for entry in entries.values()}
    print(f"     覆盖 {len(pages)} 篇：{'、'.join(sorted(pages))}")
    for key, entry in entries.items():
        print(f"     {key}  revid={entry['revision']}  "
              f"ts={entry['retrieved_at']}  {len(entry['quote'])}字  "
              f"sha={entry['sha256'][:12]}…")
    print(f"     总目页 revid={main_record['revid']}  ts={document['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
