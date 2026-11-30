"""从 AreaCity 生成中国省市区三级行政区划表（`engine/data/regions.json`）。

为什么要第二份地理数据：GeoNames（`scripts/gen_cities.py`）对中国县级政区覆盖不完整——
湖南娄底的新化县（130 万人）在 GeoNames 全国全量掽里都**没有这一条**，
而冷水江、涟源、双峰都有。用户填「新化县」时查不到坐标，根因在这里，不在界面。

两份数据分工，别混：

| 数据 | 用途 | 许可证 |
|---|---|---|
| `cities.json`（GeoNames） | **别名检索**：拼音、罗马字、旧名（Peking/北平/沪…） | CC BY 4.0 |
| `regions.json`（AreaCity） | **官方三级名称 + 官方坐标**：省→市→区县，用于下拉选择 | MIT |

数据源：https://github.com/xiangyuecn/AreaCity-JsSpider-StatsGov （MIT）
    ok_geo.csv          省市区名称 + 坐标（geo 列是「经度 纬度」的中心点）
    ok_data_level3.csv  同一套 id 的拼音（检索用）

用法（先把 release 资产解开到 `_tools/areacity/`）：

    .\\_tools\\python311\\python.exe scripts\\gen_regions.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO_SRC = ROOT / "_tools" / "areacity" / "ok_geo.csv"
CITIES_SRC = ROOT / "engine" / "data" / "cities.json"   # GeoNames，用来补区划表缺的坐标

# 地名后缀：匹配 GeoNames 与区划表时要能吃掉「新化县」/「新化」
SUFFIXES = ("特别行政区", "自治区", "自治县", "自治州", "自治旗",
            "地区", "新区", "省", "县", "市", "区", "旗", "盟")
PINYIN_SRC = ROOT / "_tools" / "areacity" / "ok_data_level3.csv"
DEFAULT_OUT = ROOT / "engine" / "data" / "regions.json"

# 直辖市的"市"这一级与省同名（北京市 → 北京市），保留原样：下拉里显示成
# 「北京市 → 北京市 → 东城区」虽然重复，但删掉一层会让 id 链断掉，坐标就没法回查。
csv.field_size_limit(1 << 30)


def load_pinyin(path: Path) -> dict[str, str]:
    """id → 拼音（不带声调、空格分词），只用于检索，不参与展示。"""
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            ident = (row.get("id") or "").strip()
            pinyin = (row.get("pinyin") or "").strip()
            if ident and pinyin:
                out[ident] = pinyin
    return out


def load_geonames(path: Path) -> dict[tuple[str, str], tuple[float, float]]:
    """(省, 去后缀名) → 坐标。只用来补区划表里缺中心点的节点。

    必须**按省限定**：台湾省 358 个区县都没有中心点，靠这个补上了市一级
    （台北/高雄/台中/台南…），区县仍退回市坐标（同城区内差几公里，可接受）。
    不限定省的话，「大安区」会去配到大庆的大同区之类，错得更离谱。
    """
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    out: dict[tuple[str, str], tuple[float, float]] = {}
    for row in payload.get("cities", []):
        province = (row.get("province") or "").strip()
        if not province:
            continue
        names = {row.get("name") or "", row.get("zh") or ""}
        names |= {alias for alias in (row.get("aliases") or [])
                  if any("\u4e00" <= ch <= "\u9fff" for ch in alias)}
        for name in names:
            if not name:
                continue
            key = (province, strip_name(name))
            out.setdefault(key, (float(row["lat"]), float(row["lon"])))
    return out


def strip_name(name: str) -> str:
    for suffix in SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def parse_geo(row: dict) -> tuple[float, float] | None:
    raw = (row.get("geo") or "").strip()
    if not raw:
        return None
    parts = raw.split()
    if len(parts) != 2:
        return None
    try:
        lng, lat = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    if not (3.0 < lat < 54.0 and 73.0 < lng < 136.0):
        return None
    return lng, lat


def backfill_coords(tree: dict, geonames: dict[tuple[str, str], tuple[float, float]]) -> dict:
    """给缺坐标的市/区县补 GeoNames 坐标，并逐条记 `geo_source`。"""
    filled = {"city": 0, "county": 0}
    for province in tree["provinces"]:
        for city in province["cities"]:
            if city.get("lat") is None:
                hit = geonames.get((strip_name(province["name"]), strip_name(city["name"])))
                if hit:
                    city["lat"], city["lon"] = round(hit[0], 6), round(hit[1], 6)
                    city["geo_source"] = "geonames"
                    filled["city"] += 1
            for county in city["counties"]:
                if county.get("lat") is None:
                    hit = geonames.get((strip_name(province["name"]),
                                        strip_name(county["name"])))
                    if hit:
                        county["lat"], county["lon"] = round(hit[0], 6), round(hit[1], 6)
                        county["geo_source"] = "geonames"
                        filled["county"] += 1
    return filled


def build(geo_src: Path, pinyin: dict[str, str]) -> tuple[dict, dict]:
    provinces: dict[str, dict] = {}
    cities: dict[str, dict] = {}
    counties: list[dict] = []
    skipped = {"no_geo": 0, "no_parent": 0, "bad_deep": 0}

    with open(geo_src, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        # 列顺序固定：id,pid,deep,name,ext_path,geo,polygon —— polygon 列很大，逐行处理完就丢
        for row in reader:
            ident = (row.get("id") or "").strip()
            parent = (row.get("pid") or "").strip()
            deep = (row.get("deep") or "").strip()
            name = (row.get("name") or "").strip()
            if not ident or not name:
                continue
            coord = parse_geo(row)
            if deep == "0":
                if coord is None:
                    skipped["no_geo"] += 1
                    continue
                provinces[ident] = {"id": int(ident), "name": name,
                                    "lat": round(coord[1], 6), "lon": round(coord[0], 6),
                                    "cities": []}
            elif deep == "1":
                # **坐标缺失不丢整条**：丢一个市会连它的所有区县一起丢
                # （第一版就是这样把 20 个市、358 个区县弄没的，包括用户要选的县）。
                # 缺坐标时留空，查询时按上级坐标兜底，并在结果里标 approximate。
                city = {"id": int(ident), "name": name, "counties": []}
                if coord is None:
                    skipped["no_geo"] += 1
                else:
                    city["lat"] = round(coord[1], 6)
                    city["lon"] = round(coord[0], 6)
                cities[ident] = city
                province = provinces.get(parent)
                if province is None:
                    skipped["no_parent"] += 1
                    continue
                province["cities"].append(city)
            elif deep == "2":
                # 区县这一级**允许没有坐标**：宁可让它只能被"选中后按市坐标兜底"，
                # 也不要因为缺一条中心点就整条丢掉——丢掉的正是用户要选的那个县。
                county = {"id": int(ident), "name": name,
                          "pinyin": pinyin.get(ident, "")}
                if coord is None:
                    skipped["no_geo"] += 1
                else:
                    county["lat"] = round(coord[1], 6)
                    county["lon"] = round(coord[0], 6)
                city = cities.get(parent)
                if city is None:
                    skipped["no_parent"] += 1
                    continue
                city["counties"].append(county)
                counties.append(county)
            else:
                skipped["bad_deep"] += 1

    tree = {"provinces": [provinces[key] for key in sorted(provinces, key=int)]}
    return tree, {"skipped": skipped, "counties": len(counties)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 engine/data/regions.json")
    parser.add_argument("--geo", type=Path, default=GEO_SRC)
    parser.add_argument("--pinyin", type=Path, default=PINYIN_SRC)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cities", type=Path, default=CITIES_SRC)
    args = parser.parse_args(argv)

    if not args.geo.exists():
        print(f"缺少 {args.geo}", file=sys.stderr)
        print("先解开 AreaCity 的 ok_geo.csv.7z 到 _tools/areacity/（见本脚本头部）",
              file=sys.stderr)
        return 2

    pinyin = load_pinyin(args.pinyin)
    tree, stats = build(args.geo, pinyin)
    filled = backfill_coords(tree, load_geonames(args.cities))
    stats["backfilled"] = filled
    provinces = tree["provinces"]
    cities = sum(len(p["cities"]) for p in provinces)

    # 三条硬校验：数据残缺时**直接失败**，不生成一个看起来正常但少省份的表
    if len(provinces) < 31:
        print(f"只解析出 {len(provinces)} 个省级行政区，数据不完整", file=sys.stderr)
        return 2
    # 数据里的区县名带后缀（「新化县」「昆山市」），所以按前缀匹配
    names = [county["name"] for p in provinces for c in p["cities"] for county in c["counties"]]
    for required in ("新化", "昆山", "义乌", "朝阳", "东城"):
        if not any(name.startswith(required) for name in names):
            print(f"缺县级条目：{required}", file=sys.stderr)
            return 2

    payload = {
        "source": {
            "dataset": "AreaCity-JsSpider-StatsGov ok_geo.csv（省市区三级 + 中心点坐标）",
            "url": "https://github.com/xiangyuecn/AreaCity-JsSpider-StatsGov",
            "license": "MIT",
            "attribution": "AreaCity-JsSpider-StatsGov（MIT）",
            "generated": date.today().isoformat(),
            "generator": "scripts/gen_regions.py",
            "scope": "省(0)/市(1)/区县(2) 三级；坐标取自数据源的 geo 列（中心点）",
            "stats": {"provinces": len(provinces), "cities": cities,
                      "counties": stats["counties"], "skipped": stats["skipped"]},
        },
        **tree,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
    size_kb = args.out.stat().st_size / 1024
    print(f"GeoNames 兜底补坐标：市 {filled['city']} 条 / 区县 {filled['county']} 条")
    print(f"写入 {args.out.relative_to(ROOT)}：{len(provinces)} 省 / {cities} 市 / "
          f"{stats['counties']} 区县，{size_kb:.0f} KB，跳过 {stats['skipped']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())