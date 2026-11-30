"""从 GeoNames 生成中国城市坐标表（`engine/data/cities.json`）。

为什么要有这个脚本：城市坐标是**数据**，不是代码。手工往源码里敲 300 多条经纬度
等于编造数据，无法回溯、无法更新、也无法证明对不对。这里把来源固定下来：

    数据源：GeoNames `cities1000`（https://download.geonames.org/export/dump/）
           —— 用 `cities1000` 而不是 `cities15000`：后者的下限是 1.5 万人，
           县级市（昆山、义乌、桐乡…）因此整片缺失，而出生地差一个县，
           真太阳时可能差几分钟、上升点可能差一度（doc-县界问题）。
    许可证：CC BY 4.0 —— 必须署名，见 THIRD_PARTY.md
    取用范围：country_code ∈ {CN, HK, MO, TW} 且 feature class = P（居民点）

每条都保留 `geonameid`，任何一条都能回 https://www.geonames.org/<id> 核对。

用法：

    .\\_tools\\python311\\python.exe scripts\\gen_cities.py

`cities15000.txt` 默认从 `_tools\\geo\\` 读取（该目录不入库，只留生成物）。
下载（TUN 或代理可用时）：

    curl -L -o _tools\\geo\\cities15000.zip https://download.geonames.org/export/dump/cities15000.zip
    Expand-Archive _tools\\geo\\cities15000.zip -DestinationPath _tools\\geo
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT / "_tools" / "geo" / "cities1000.txt"
ADMIN1_SRC = ROOT / "_tools" / "geo" / "admin1CodesASCII.txt"
DEFAULT_OUT = ROOT / "engine" / "data" / "cities.json"

COUNTRIES = {"CN", "HK", "MO", "TW"}

# 只收居民点：PPLC 首都 / PPLA 一级行政中心 / PPLA2..4 各级驻地 / PPL 普通城镇。
# 排除 PPLX（城区片段）、PPLL（废弃）、PPLQ（废弃）等——它们会造成同名误判。
FEATURE_CODES = {"PPLC", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPL"}

# 港澳台与大陆全境在数据里都是 UTC+8 且无夏令时，所以偏移可以钉死。
# 一旦收录海外城市，这里必须换成 IANA 时区 + 按出生日期判夏令时，不能再用固定值。
TZ_OFFSETS = {
    "Asia/Shanghai": 480,
    "Asia/Hong_Kong": 480,
    "Asia/Taipei": 480,
    "Asia/Urumqi": 480,
    "Asia/Macau": 480,
}

MAX_ALIASES = 12

# GeoNames 的 admin1 是数字码（CN.33 之类），接口里要给用户看中文省名。
# 这张表按 ISO 3166-2:CN 的省级顺序写死——省级行政区是固定的、可核对的东西，
# 不像经纬度那样会随时间与数据源变。生成时逐条校验，缺一个就直接失败（不静默留空）。
PROVINCE_CN = {
    "Anhui": "安徽", "Beijing": "北京", "Chongqing": "重庆", "Fujian": "福建",
    "Gansu": "甘肃", "Guangdong": "广东", "Guangxi": "广西", "Guizhou": "贵州",
    "Hainan": "海南", "Hebei": "河北", "Heilongjiang": "黑龙江", "Henan": "河南",
    "Hubei": "湖北", "Hunan": "湖南", "Inner Mongolia": "内蒙古", "Jiangsu": "江苏",
    "Jiangxi": "江西", "Jilin": "吉林", "Liaoning": "辽宁", "Ningxia": "宁夏",
    "Qinghai": "青海", "Shaanxi": "陕西", "Shandong": "山东", "Shanghai": "上海",
    "Shanxi": "山西", "Sichuan": "四川", "Tianjin": "天津", "Xinjiang": "新疆",
    "Tibet": "西藏", "Xizang": "西藏", "Yunnan": "云南", "Zhejiang": "浙江",
    "Hong Kong": "香港", "Macau": "澳门", "Macao": "澳门", "Taiwan": "台湾",
}


def _cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _char_frequency(rows: list[list[str]]) -> dict[str, int]:
    """整个数据集里每个汉字出现的次数。

    用途只有一个：在一堆中文别名里挑"最可能是常用简体写法"的那个。
    GeoNames 会给昆山同时挂「昆山」和「崑山」，两者都是合法 CJK，没有 opencc
    就分不出繁简；但常用字在几千个地名里出现得多（昆：昆明/昆山…），
    生僻异体字出现得少（崑）。用频率当代理，比"取第一个"更稳，也不需要新依赖。
    """
    freq: dict[str, int] = {}
    for aliases in rows:
        for alias in aliases:
            for ch in alias:
                if "\u4e00" <= ch <= "\u9fff":
                    freq[ch] = freq.get(ch, 0) + 1
    return freq


def _display_name(name: str, aliases: list[str],
                  freq: dict[str, int] | None = None) -> str:
    """给人看的名字：优先纯中文短名，其次原样（罗马字）。

    为什么不能直接用 `name`：GeoNames 的 `name` 是罗马字（Kunshan、Yiwu），
    界面上写「江苏 Kunshan」对中文用户没有意义。中文在 alternatenames 里。
    但**不是每条都有中文**（寿光、常熟就没有），缺的时候照实写罗马字，
    不猜、不音译——猜出来的地名用户没法核对。
    """
    if _cjk(name):
        return name
    chinese = [alias for alias in aliases if _cjk(alias)]
    # 「虞山镇」「XX街道」是驻地片区名，不是这个地名本身：
    # 用户搜「常熟」时列表里写「虞山镇」会以为查错了。带这些后缀的最后才考虑。
    village_suffix = ("镇", "街道", "社区", "村", "乡", "片区")
    plain = [alias for alias in chinese if not alias.endswith(village_suffix)]
    chinese = plain or chinese
    if not chinese:
        return name
    # 「昆山市」不如「昆山」：去掉常见行政后缀后更短更像地名
    def _rank(alias: str) -> tuple[int, int]:
        stripped = alias
        for suffix in ("特别行政区", "自治州", "地区", "市", "县", "区"):
            if stripped.endswith(suffix) and len(stripped) > len(suffix) + 1:
                stripped = stripped[: -len(suffix)]
                break
        return (0 if len(alias) <= 4 else 1, len(alias))

    if freq:
        chinese = sorted(chinese,
                         key=lambda alias: (-sum(freq.get(ch, 0) for ch in alias),
                                            _rank(alias)))
    best = chinese[0]
    for suffix in ("特别行政区", "自治州", "地区", "市", "县", "区"):
        if best.endswith(suffix) and len(best) > len(suffix) + 1:
            return best[: -len(suffix)]
    return best


def _alias_variants(essentials: list[str], others: list[str]) -> list[str]:
    """别名表：`name` / `asciiname` 必留，其余名额按「中文优先、短的优先」填。

    为什么必须留 essentials：北京有「北京/北京市/北平/燕京…」等一堆中文别名，
    早期实现按长度截断，把 `Beijing` 挤出名额，导致 `city_coords("beijing")` 查不到。
    """
    kept: list[str] = []
    for item in essentials:
        name = item.strip()
        if name and name not in kept:
            kept.append(name)
    extras: list[str] = []
    for item in others:
        name = item.strip()
        if not name or name in kept or name in extras:
            continue
        extras.append(name)
    extras.sort(key=lambda s: (0 if _cjk(s) else 1, len(s)))
    return (kept + extras)[:MAX_ALIASES]


# 港澳台不分省：地名本身就是省级。GeoNames 给的是区级/堂区级码
# （HK.KCW = Central and Western 之类），逐个翻译没有意义——出生地精确到区，
# 但"省"这一栏写「香港」是对的、也可核对。
SPECIAL_REGION = {"HK": "香港", "MO": "澳门", "TW": "台湾"}


def load_provinces(path: Path) -> dict[str, str]:
    """admin1 码（`CN.33`）→ 中文省名。数据缺失或映射不全时抛错。

    大陆按 34 个省级行政区严格映射；港澳台统一落到区名本身。
    """
    if not path.exists():
        raise FileNotFoundError(f"缺少 {path}（admin1CodesASCII.txt）")
    mapping: dict[str, str] = {}
    unknown: list[str] = []
    for line in io.open(path, encoding="utf-8"):
        cols = line.rstrip("\n").split("\t")
        if len(cols) < 2:
            continue
        code, english = cols[0], cols[1]
        if not code.startswith(("CN.", "HK.", "MO.", "TW.")):
            continue
        country, _local = code.split(".", 1)
        if country in SPECIAL_REGION:
            mapping[code] = SPECIAL_REGION[country]
            continue
        chinese = PROVINCE_CN.get(english)
        if chinese is None:
            unknown.append(f"{code}={english}")
            continue
        mapping[code] = chinese
    if unknown:
        raise ValueError("admin1 英文名没有中文映射：" + "、".join(sorted(set(unknown))))
    return mapping


def parse(src: Path, provinces: dict[str, str] | None = None) -> list[dict]:
    cities: list[dict] = []
    raw_aliases: list[list[str]] = []
    skipped_tz = 0
    with io.open(src, encoding="utf-8") as handle:
        for line in handle:
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 19:
                continue
            (geonameid, name, asciiname, alternates, lat, lon, fclass, fcode,
             cc, _cc2, admin1, *_rest) = cols
            if cc not in COUNTRIES or fclass != "P" or fcode not in FEATURE_CODES:
                continue
            tz = cols[17]
            if tz not in TZ_OFFSETS:
                skipped_tz += 1
                continue
            aliases = _alias_variants([name, asciiname], alternates.split(","))
            raw_aliases.append(aliases)
            try:
                population = int(cols[14] or 0)
            except ValueError:
                population = 0
            cities.append({
                "id": int(geonameid),
                "name": name,
                "zh": "",   # 两遍：先收全量别名统计字频，再填展示名
                "aliases": aliases,
                "lat": round(float(lat), 4),
                "lon": round(float(lon), 4),
                "tz": tz,
                "pop": population,
                "admin1": admin1,
                "province": (provinces or {}).get(f"{cc}.{admin1}", ""),
            })
    freq = _char_frequency(raw_aliases)
    for city in cities:
        city["zh"] = _display_name(city["name"], city["aliases"], freq)
    # 人口降序：同名地（如「朝阳」）查表时大城优先，行为可预测
    cities.sort(key=lambda c: (-c["pop"], c["id"]))
    return cities


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 engine/data/cities.json")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--admin1", type=Path, default=ADMIN1_SRC)
    args = parser.parse_args(argv)

    if not args.src.exists():
        print(f"缺少数据源：{args.src}", file=sys.stderr)
        print("先下载 cities15000.zip 并解压到 _tools/geo/（见本脚本头部）", file=sys.stderr)
        return 2

    try:
        provinces = load_provinces(args.admin1)
    except (FileNotFoundError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    cities = parse(args.src, provinces)
    # 有几条在 GeoNames 里 admin1 为空（公园、堂区、老地名）。**丢掉**而不是留空：
    # 界面上的省名是给用户判断"这是不是我要的那个地方"用的，留空等于给一行空白，
    # 用户没法核对。丢掉多少条要记在 source 里，别让"少了"变成看不见的事。
    kept = [c for c in cities if c["province"]]
    dropped = len(cities) - len(kept)
    cities = kept
    payload = {
        "source": {
            "dataset": f"GeoNames {args.src.stem}",
            "url": f"https://download.geonames.org/export/dump/{args.src.stem}.zip",
            "license": "CC BY 4.0",
            "attribution": "GeoNames (https://www.geonames.org/), CC BY 4.0",
            "generated": date.today().isoformat(),
            "generator": "scripts/gen_cities.py",
            "scope": "country_code in {CN, HK, MO, TW}; feature class P",
            "granularity": "含县级驻地（cities1000 下限 1000 人）",
            "dropped_without_admin1": dropped,
        },
        "tz_offsets": TZ_OFFSETS,
        "cities": cities,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    size_kb = args.out.stat().st_size / 1024
    print(f"写入 {args.out.relative_to(ROOT)}：{len(cities)} 条，{size_kb:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())