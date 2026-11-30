"""出生信息（槽位）与出生地查表。

M1 时期这些长在 `extract.py` 里，和"从自由文本里抠槽位"的正则混在一处。
产品改成选择式之后不再从文本抽取（用户在表单里选），所以：
抽取用的正则与追问文案全部删掉，只留真正被排盘用到的两样东西——`Slots` 与城市坐标。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


@dataclass
class Slots:
    birth_date: str | None = None          # YYYY-MM-DD
    hour: int | None = None                # 0-23，None = 未知
    minute: int = 0
    time_precision: str = "L3"             # L0/L1/L2/L3，见 engine/common/calendar.py
    gender: str | None = None              # male/female
    birthplace: str | None = None
    calendar_type: str = "solar"
    # 农历闰月：`birth_date` 是农历时，同一个月可能有两个（如 2020 闰四月）。
    # 不传的话引擎按"非闰月的那一个"换算，差近一个月，而四柱会整轮换——静默错，必须能表达。
    is_leap_month: bool = False
    extras: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "birth_date": self.birth_date,
            "hour": self.hour,
            "minute": self.minute,
            "time_precision": self.time_precision,
            "gender": self.gender,
            "birthplace": self.birthplace,
            "calendar_type": self.calendar_type,
        "is_leap_month": self.is_leap_month,
        }

    def birth(self) -> dict | None:
        """转成各引擎通用的 `birth` 结构；日期不全时返回 None（由调用方拒绝排盘）。"""
        if not self.birth_date:
            return None
        try:
            year, month, day = (int(part) for part in self.birth_date.split("-")[:3])
        except (TypeError, ValueError):
            return None
        return {"year": year, "month": month, "day": day,
                "hour": self.hour if self.hour is not None else 0,
                "minute": self.minute or 0}


# 城市坐标：内置常用城市，够跑通流程；生产应换成正式地理编码（到时只改这一个函数）
CITY_COORDS: dict[str, tuple[float, float]] = {
    "北京": (39.90, 116.41), "上海": (31.23, 121.47), "广州": (23.13, 113.26),
    "深圳": (22.54, 114.06), "天津": (39.13, 117.20), "重庆": (29.56, 106.55),
    "成都": (30.57, 104.07), "杭州": (30.27, 120.16), "南京": (32.06, 118.80),
    "武汉": (30.59, 114.31), "西安": (34.34, 108.94), "苏州": (31.30, 120.58),
    "长沙": (28.23, 112.94), "郑州": (34.75, 113.63), "青岛": (36.07, 120.38),
    "沈阳": (41.81, 123.43), "大连": (38.91, 121.61), "厦门": (24.48, 118.09),
    "福州": (26.07, 119.30), "昆明": (25.04, 102.72), "合肥": (31.82, 117.23),
    "济南": (36.65, 117.12), "哈尔滨": (45.80, 126.53), "长春": (43.82, 125.32),
    "石家庄": (38.04, 114.51), "太原": (37.87, 112.55), "南昌": (28.68, 115.86),
    "贵阳": (26.65, 106.63), "南宁": (22.82, 108.32), "兰州": (36.06, 103.83),
    "西宁": (36.62, 101.78), "银川": (38.49, 106.23), "乌鲁木齐": (43.83, 87.62),
    "拉萨": (29.65, 91.14), "海口": (20.04, 110.32), "呼和浩特": (40.84, 111.75),
    "香港": (22.32, 114.17), "澳门": (22.20, 113.55), "台北": (25.03, 121.57),
}


# 全国城市表（GeoNames，CC BY 4.0）。由 scripts/gen_cities.py 生成，含 geonameid 可回查。
# 为什么不写进源码：3000 条经纬度手敲等于编造数据，既不可核对也不可更新。
_CITIES_PATH = Path(__file__).resolve().parent.parent / "data" / "cities.json"

# 地名后缀：用户会写「北京市」「香港特别行政区」，查表时要能落到「北京」「香港」
_PLACE_SUFFIXES = ("特别行政区", "特別行政區", "自治州", "地区", "市", "县", "區", "区")


@lru_cache(maxsize=1)
def _catalog() -> dict:
    """一次读盘，建三张表：行、别名索引、省×别名索引。

    为什么合成一个缓存：以前这是三个各自 `lru_cache` 的函数，只清其中一个
    （测试里换掉数据文件、或以后做热更新）会留下一层旧数据，
    出现"刚换的数据一半生效"这种极难查的状态。现在只有一个入口，`clear_city_cache()` 清它。
    """
    rows: tuple[dict, ...] = ()
    if _CITIES_PATH.exists():
        payload = json.loads(_CITIES_PATH.read_text(encoding="utf-8"))
        rows = tuple(payload.get("cities", []))
    index: dict[str, dict] = {}
    province_index: dict[tuple[str, str], dict] = {}
    # 生成时已按人口降序：同名地先到先得，大城优先
    for city in rows:
        province = city.get("province") or ""
        for alias in city.get("aliases", []):
            for key in _place_keys(alias):
                index.setdefault(key, city)
                if province:
                    province_index.setdefault((province, key), city)
    return {"rows": rows, "index": index, "province_index": province_index}


def clear_city_cache() -> None:
    """换掉城市数据文件之后必须调用；测试也用它模拟"数据缺失"。"""
    _catalog.cache_clear()


def _city_rows() -> tuple[dict, ...]:
    return _catalog()["rows"]


def _city_index() -> dict[str, dict]:
    """别名 → 城市条目。数据缺失时返回空表（不抛异常，让上游走"查不到"分支）。"""
    return _catalog()["index"]


def _province_index() -> dict[tuple[str, str], dict]:
    """(省, 别名) → 城市条目。

    为什么需要它：扩到县级之后重名变多了（「朝阳」既是辽宁的市辖区、也是北京的区），
    只按名字查会静默落到人口最多的那个。用户写了「江苏省昆山市」这种带省名的写法时，
    必须按省筛。
    """
    return _catalog()["province_index"]


def _strip_place(name: str) -> str:
    for suffix in ("特别行政区", "维吾尔自治区", "壮族自治区", "回族自治区",
                   "自治区", "省", "市"):
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def provinces() -> list[str]:
    """数据里出现过的省名（界面做省筛选时用，不写死）。"""
    return sorted({city.get("province") or "" for city in _city_rows()} - {""})


def _place_keys(raw: str) -> list[str]:
    """一个地名能对上的所有写法：原样、去后缀、小写（英文）。"""
    text = (raw or "").strip()
    if not text:
        return []
    keys = [text]
    stripped = text
    for suffix in _PLACE_SUFFIXES:
        if stripped.endswith(suffix) and len(stripped) > len(suffix):
            stripped = stripped[: -len(suffix)]
            keys.append(stripped)
            break
    lower = text.lower()
    if lower not in keys:
        keys.append(lower)
    return keys


def search_places(query: str | None, limit: int = 8) -> list[dict]:
    """地名搜索：给界面做"填地名就联想"。

    排序规则说清：先按"是否以查询词开头"，再按人口降序。
    不做拼音/模糊匹配——猜出来的地名比让人多打两个字糟得多（填错地名 = 整盘偏）。
    """
    text = (query or "").strip()
    if not text:
        return []
    needle = text.lower()
    scored: list[tuple[int, int, dict]] = []
    for city in _city_rows():
        best = 9
        for alias in city.get("aliases", []):
            alias_l = alias.lower()
            if alias_l == needle:
                best = min(best, 0)
            elif alias_l.startswith(needle):
                best = min(best, 1)
            elif needle in alias_l:
                best = min(best, 2)
        if best == 9:
            continue
        scored.append((best, -int(city.get("pop") or 0), city))
    scored.sort(key=lambda item: (item[0], item[1], item[2].get("id", 0)))
    out: list[dict] = []
    for _, _, city in scored[: max(1, limit)]:
        province = city.get("province") or ""
        shown = city.get("zh") or city["name"]
        out.append({
            "label": f"{province} {shown}" if province else shown,
            "name": shown,
            "province": province,
            "lat": city["lat"],
            "lon": city["lon"],
            "tz": city["tz"],
            "pop": city.get("pop"),
        })
    return out


def city_coords(name: str | None) -> dict | None:
    """城市名 → 星盘需要的出生地结构；查不到返回 None（由调用方决定降级）。

    三级顺序，每一级都有理由：
    1. 39 城已验证表：人工校准过，坐标不随数据源变动；
    2. 行政区划表（`engine/orchestrator/regions.py`，AreaCity MIT）：唯一能给"到县"的一级，
       也是唯一认「湖南省 娄底市 新化县」这种三级链路的；
    3. GeoNames 别名表（CC BY 4.0）：负责拼音、罗马字、旧名（Peking/北平），
       以及区划表里没有的写法——它的县级覆盖不全（新化县就没有这一条）。

    时区这里**只给 IANA 区名，不给固定偏移**：中国 1986–1991 年实行夏令时
    （每年 4 月中旬到 9 月中旬 +09:00），偏移必须按出生日期算
    （`engine/common/timezone.py`）。以前这里写死 480，那几个夏天出生的人
    上升整盘偏约 15°、时柱偏 60 分钟，而报告看起来完全正常。
    """
    if not name:
        return None
    keys = _place_keys(name)
    if not keys:
        return None
    for key in keys:
        coords = CITY_COORDS.get(key)
        if coords:
            return {"name": key, "latitude": coords[0], "longitude": coords[1],
                    "tz": _zone_of(key), "source": "curated"}
    # ② 行政区划表：优先。它回答的第一个问题正是"这是哪个县"。
    from engine.orchestrator import regions as _regions

    found = _regions.resolve(name)
    if found:
        # `name` 回显**用户自己写的那个写法**（取最具体的末段），官方全称放在 label/official：
        # 用户写「景德镇」、报告显示「景德镇市」没问题，但写「常熟」冒出「虞山」就会以为查错了。
        typed = [token for token in str(name).replace(",", " ").split() if token]
        return {"name": typed[-1] if typed else found["name"],
                "official": found["name"],
                "latitude": found["latitude"],
                "longitude": found["longitude"],
                "tz": _zone_of(found["province"]),
                "province": _strip_place(found["province"]),
                "label": found["label"],
                "approximate": found["approximate"],
                "ambiguous": found["ambiguous"],
                "alternatives": found.get("alternatives") or [],
                "source": "regions"}

    # 「江苏省昆山市」这类带省名的写法：先拆省，再按省筛，最后才退到全国索引。
    # 不拆的话，带省名的输入会整串查不到（用户明明写得更精确，却得到"查不到"）。
    for province in provinces():
        if not name.startswith(province):
            continue
        rest = name[len(province):].lstrip("省市区县")
        for key in _place_keys(rest):
            city = _province_index().get((province, key))
            if city:
                # 显示用户自己写的那个名字，不换成"标准名"：
                # 用户写「常熟」，界面上冒出「虞山」会以为查错了地方。
                shown = key or city.get("zh") or city["name"]
                return {"name": shown, "latitude": city["lat"],
                        "longitude": city["lon"], "tz": _zone_of(city["name"]),
                "source": "geonames",
                        "province": province}
    index = _city_index()
    for key in keys:
        city = index.get(key)
        if city:
            return {"name": key, "latitude": city["lat"],
                    "longitude": city["lon"],
                    "tz": _zone_of(city["name"]), "source": "geonames",
                    "province": city.get("province") or ""}
    return None


def _zone_of(name: str) -> str:
    """城市名 → IANA 时区；港澳台各自成区，其余按北京时。"""
    from engine.common.timezone import DEFAULT_ZONE_CN, ZONE_BY_PLACE

    return ZONE_BY_PLACE.get(name, DEFAULT_ZONE_CN)
