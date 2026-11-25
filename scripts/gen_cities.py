"""从 GeoNames 生成中国城市坐标表（`engine/data/cities.json`）。

为什么要有这个脚本：城市坐标是**数据**，不是代码。手工往源码里敲 300 多条经纬度
等于编造数据，无法回溯、无法更新、也无法证明对不对。这里把来源固定下来：

    数据源：GeoNames `cities15000`（https://download.geonames.org/export/dump/）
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
DEFAULT_SRC = ROOT / "_tools" / "geo" / "cities15000.txt"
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


def _cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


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


def parse(src: Path) -> list[dict]:
    cities: list[dict] = []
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
            try:
                population = int(cols[14] or 0)
            except ValueError:
                population = 0
            cities.append({
                "id": int(geonameid),
                "name": name,
                "aliases": aliases,
                "lat": round(float(lat), 4),
                "lon": round(float(lon), 4),
                "tz": tz,
                "pop": population,
                "admin1": admin1,
            })
    # 人口降序：同名地（如「朝阳」）查表时大城优先，行为可预测
    cities.sort(key=lambda c: (-c["pop"], c["id"]))
    return cities


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 engine/data/cities.json")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    if not args.src.exists():
        print(f"缺少数据源：{args.src}", file=sys.stderr)
        print("先下载 cities15000.zip 并解压到 _tools/geo/（见本脚本头部）", file=sys.stderr)
        return 2

    cities = parse(args.src)
    payload = {
        "source": {
            "dataset": "GeoNames cities15000",
            "url": "https://download.geonames.org/export/dump/cities15000.zip",
            "license": "CC BY 4.0",
            "attribution": "GeoNames (https://www.geonames.org/), CC BY 4.0",
            "generated": date.today().isoformat(),
            "generator": "scripts/gen_cities.py",
            "scope": "country_code in {CN, HK, MO, TW}; feature class P",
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