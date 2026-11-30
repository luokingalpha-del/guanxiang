"""中国省市区三级行政区划（AreaCity，MIT）。

职责只有一件：把用户选/填的地名，解成**唯一一个**驻地坐标，或者明确说"解不出/有歧义"。

为什么和 `slots.city_coords` 分开：那份是"地名检索"（GeoNames 的别名表，负责拼音、罗马字、
旧名），这份是"官方行政区划"（省市区县的完整名称与中心点）。两者答的不是同一个问题：

- 「Peking」「北平」→ 只能靠 GeoNames 的别名；
- 「娄底市新化县」→ 只能靠这份（GeoNames 里没有新化县这一条，见 `scripts/gen_regions.py`）。

歧义不猜成"某地"，而是把候选与已选一并交回：
`朝阳` 既是北京朝阳区、也是辽宁朝阳市/朝阳县、还是吉林长春朝阳区。
以行政区划数据为例，同名地靠 `province`/`city` 限定就能分开——界面上是三级选择，
所以进到这里时通常是「北京市 朝阳区」这种带链路的写法。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

REGIONS_PATH = Path(__file__).resolve().parent.parent / "data" / "regions.json"

# 地名后缀：用户/数据里可能带也可能不带（「新化」/「新化县」）
SUFFIXES = ("自治县", "自治州", "自治旗", "特别行政区", "地区", "新区",
            "县", "市", "区", "旗", "盟", "省")


def _strip(name: str) -> str:
    text = (name or "").strip()
    for suffix in SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)]
    return text


@lru_cache(maxsize=1)
def _payload() -> dict:
    if not REGIONS_PATH.exists():
        return {}
    return json.loads(REGIONS_PATH.read_text(encoding="utf-8"))


def available() -> bool:
    return bool(_payload().get("provinces"))


def clear_cache() -> None:
    """清两级缓存。**必须两个都清**：只清 `_payload` 会留下一个按空表建好的 `_index`，
    之后所有查询都静默返回空、退化成 GeoNames——数据明明在，却查不到。
    （这是实测踩到的：一条"数据文件缺失"的测试跑完之后，后续测试的坐标全部变回旧值。）"""
    _payload.cache_clear()
    _index.cache_clear()


def tree() -> dict:
    """整棵树给界面做三级下拉。缺数据时返回空列表，由调用方提示"没有区划数据"。"""
    payload = _payload()
    return {
        "source": payload.get("source", {}),
        "provinces": payload.get("provinces", []),
    }


@lru_cache(maxsize=1)
def _index() -> dict:
    """建三张扁平索引：按名、按(省,名)、按(省,市,名)。"""
    province_by_name: dict[str, dict] = {}
    city_by_name: dict[str, list[tuple[dict, dict]]] = {}
    county_by_name: dict[str, list[tuple[dict, dict, dict]]] = {}
    county_by_chain: dict[tuple[str, str, str], tuple[dict, dict, dict]] = {}
    for province in _payload().get("provinces", []):
        province_by_name.setdefault(_strip(province["name"]), province)
        province_by_name.setdefault(province["name"], province)
        for city in province.get("cities", []):
            city_by_name.setdefault(_strip(city["name"]), []).append((province, city))
            city_by_name.setdefault(city["name"], []).append((province, city))
            for county in city.get("counties", []):
                county_by_name.setdefault(_strip(county["name"]), []).append(
                    (province, city, county))
                county_by_name.setdefault(county["name"], []).append(
                    (province, city, county))
                county_by_chain[(_strip(province["name"]), _strip(city["name"]),
                                 _strip(county["name"]))] = (province, city, county)
    return {"province": province_by_name, "city": city_by_name,
            "county": county_by_name, "chain": county_by_chain}


_LEVEL_DEPTH = {"county": 0, "city": 1, "province": 2}


def _coords(province: dict, city: dict | None, county: dict | None,
            matched_level: str) -> tuple[float, float, bool] | None:
    """取坐标：自己 → 市 → 省。

    `approximate` 只在**用了上级坐标**时为真：匹配到的就是市，用市自己的坐标不算估算；
    匹配到的是区县、而坐标退回市里，那才是估算（可能差几十公里，报告里要说）。
    """
    for level, node in (("county", county), ("city", city), ("province", province)):
        if node and node.get("lat") is not None and node.get("lon") is not None:
            return node["lat"], node["lon"], _LEVEL_DEPTH[level] > _LEVEL_DEPTH[matched_level]
    return None


def _chain(province: dict, city: dict | None, county: dict | None) -> list[str]:
    """链路显示名。相邻同名层折叠：直辖市/特别行政区在数据里是三层同名，
    显示成「香港特别行政区 香港特别行政区 香港特别行政区」是在考验用户的耐心。"""
    raw = [province["name"]]
    if city:
        raw.append(city["name"])
    if county:
        raw.append(county["name"])
    out: list[str] = []
    for name in raw:
        if not out or out[-1] != name:
            out.append(name)
    return out


def _result(province: dict, city: dict | None, county: dict | None,
            *, matched_by: str, alternatives: int = 0,
            others: list[str] | None = None) -> dict:
    matched_level = "county" if county else ("city" if city else "province")
    coord = _coords(province, city, county, matched_level)
    if coord is None:
        return {}
    lat, lon, approximate = coord
    chain = _chain(province, city, county)
    return {
        "name": (county or city or province)["name"],
        "label": " ".join(chain),
        "chain": chain,
        "province": province["name"],
        "city": city["name"] if city else "",
        "county": county["name"] if county else "",
        "latitude": lat,
        "longitude": lon,
        "approximate": approximate,
        "ambiguous": alternatives,
        # 同名地**列表**：只给数量不够用——用户要知道"另一个是哪儿"才能判断选错没有
        "alternatives": others or [],
        "matched_by": matched_by,
        "source": "regions",
    }


def _split_compact(token: str) -> list[str]:
    """把紧凑写法拆成链路：`江苏省昆山市` / `北京市朝阳区` / `娄底市新化县`。

    用户不会照着空格打地名。不拆的后果不是"查不到"这么简单——查不到会落到 GeoNames，
    同一个地方于是有**两个坐标**（实测昆山：区划表 31.3855 / GeoNames 31.3776，差 2 公里）。
    同一地名必须只有一个答案。
    """
    text = token.strip()
    if not text:
        return []
    index = _index()

    def tail_after(prefix_options: tuple[str, ...]) -> str | None:
        for prefix in prefix_options:
            if len(prefix) >= 2 and text.startswith(prefix):
                return text[len(prefix):]
        return None

    # ① 省开头：省 → 市 → 区县
    for province in _payload().get("provinces", []):
        rest = tail_after((province["name"], _strip(province["name"])))
        if rest is None:
            continue
        if not rest:
            return [province["name"]]
        for city in province.get("cities", []):
            tail = tail_after_match(rest, (city["name"], _strip(city["name"])))
            if tail is None:
                continue
            if not tail:
                return [province["name"], city["name"]]
            for county in city.get("counties", []):
                if tail in (county["name"], _strip(county["name"])):
                    return [province["name"], city["name"], county["name"]]
            return [province["name"], city["name"]]
        # 省下面直接写区县（直辖市常见：北京市朝阳区 的"朝阳区"属于"北京市"这个 city，
        # 但省与市同名时上面的循环已经命中；这里兜住其它层级错位的情况）
        for city in province.get("cities", []):
            for county in city.get("counties", []):
                if rest in (county["name"], _strip(county["name"])):
                    return [province["name"], city["name"], county["name"]]
        return [province["name"]]

    # ② 市开头（省略了省）：市 → 区县
    for province in _payload().get("provinces", []):
        for city in province.get("cities", []):
            tail = tail_after_match(text, (city["name"], _strip(city["name"])))
            # 尾巴只剩一个字（「朝阳区」撞上「朝阳市」）不是链路，是名字本身，
            # 交给后面按全名查；否则「朝阳区（北京）」会被解成「辽宁省 朝阳市」。
            if tail is None or len(tail) < 2:
                continue
            for county in city.get("counties", []):
                if tail in (county["name"], _strip(county["name"])):
                    return [province["name"], city["name"], county["name"]]
            return [province["name"], city["name"]]
    return []


def tail_after_match(text: str, prefix_options: tuple[str, ...]) -> str | None:
    for prefix in prefix_options:
        if len(prefix) >= 2 and text.startswith(prefix):
            return text[len(prefix):]
    return None


def resolve(text: str | None) -> dict:
    """地名 → 一个坐标。解不出返回 `{}`（调用方继续走 GeoNames，最后才报错）。

    接受三种写法：
    - 三级链路：「湖南省 娄底市 新化县」（界面选完就发这个，**唯一无歧义**）
    - 两级：「娄底新化」「江苏省昆山」
    - 一级：「新化县」——同名时按"区县优先、再市、再省"取第一个，
      并把 `ambiguous` 设为同名候选数，界面据此提示"有同名地"。
    """
    if not text:
        return {}
    tokens = [token for token in text.replace(",", " ").replace("，", " ").split() if token]
    if not tokens:
        return {}
    index = _index()
    if not index["province"]:
        return {}

    # 紧凑写法：「江苏省昆山市」「北京市朝阳区」——用户不会照着空格打。
    # 不拆的话这类输入会整串查不到，然后落到 GeoNames，同一个地方就出现**两个坐标**
    # （实测：昆山 31.3776 vs 31.3855，差 2 公里）。同一地名必须只有一个答案。
    if len(tokens) == 1:
        parts = _split_compact(tokens[0])
        if parts:
            tokens = parts

    if len(tokens) >= 3:
        chain = (_strip(tokens[0]), _strip(tokens[1]), _strip(tokens[2]))
        hit = index["chain"].get(chain)
        if hit:
            return _result(*hit, matched_by="chain")
        return {}

    if len(tokens) == 2:
        first, second = _strip(tokens[0]), _strip(tokens[1])
        province = index["province"].get(first)
        if province is not None:
            for city in province.get("cities", []):
                if _strip(city["name"]) == second:
                    return _result(province, city, None, matched_by="province+city")
                for county in city.get("counties", []):
                    if _strip(county["name"]) == second:
                        return _result(province, city, county, matched_by="province+county")
            return {}
        # 「台北市 大安区」「娄底市 新化县」：省名省略，第一段是市。
        # 这一条以前缺失，导致台湾用户写「台北市 大安区」直接落到 GeoNames 再报"查不到坐标"
        # ——和新化县是同一类失败（能写出来的合法地名，解析路径没覆盖）。
        for province in _payload().get("provinces", []):
            for city in province.get("cities", []):
                if _strip(city["name"]) != first:
                    continue
                for county in city.get("counties", []):
                    if _strip(county["name"]) == second:
                        return _result(province, city, county, matched_by="city+county")
                return _result(province, city, None, matched_by="city")
        return {}

    target = _strip(tokens[0])
    counties = index["county"].get(target, [])
    if counties:
        province, city, county = counties[0]
        others = [label for label in
                  (" ".join(_chain(p, c, x)) for p, c, x in counties[1:4]) if label]
        return _result(province, city, county, matched_by="county",
                       alternatives=len(counties), others=others)
    cities = index["city"].get(target, [])
    if cities:
        province, city = cities[0]
        return _result(province, city, None, matched_by="city", alternatives=len(cities))
    province = index["province"].get(target)
    if province:
        return _result(province, None, None, matched_by="province")
    return {}


def search(query: str | None, limit: int = 12) -> list[dict]:
    """搜区县/市/省，返回带链路的结果。拼音也认（`xin hua` / `xinhua`）。"""
    text = (query or "").strip()
    if not text:
        return []
    needle = text.lower().replace(" ", "")

    def rank(name: str, pinyin: str = "") -> int:
        """0 精确 / 1 前缀 / 9 不匹配。只按"包含"排会让人搜「城区」得到「东城区」。"""
        bare = _strip(name).lower()
        flat = name.lower()
        if needle in (bare, flat):
            return 0
        if bare.startswith(needle) or flat.startswith(needle):
            return 1
        if pinyin and needle in pinyin:
            return 2
        return 9

    hits: list[tuple] = []
    for province in _payload().get("provinces", []):
        for city in province.get("cities", []):
            for county in city.get("counties", []):
                score = rank(county["name"], (county.get("pinyin") or "").replace(" ", ""))
                if score < 9:
                    hits.append((score, province, city, county))
    for province in _payload().get("provinces", []):
        for city in province.get("cities", []):
            score = rank(city["name"])
            if score < 9:
                hits.append((score, province, city, None))
        score = rank(province["name"])
        if score < 9:
            hits.append((score, province, None, None))
    hits.sort(key=lambda item: item[0])

    out: list[dict] = []
    seen: set[str] = set()
    for _score, province, city, county in hits:
        node = _result(province, city, county, matched_by="search")
        if not node or node["label"] in seen:
            continue
        seen.add(node["label"])
        out.append(node)
        if len(out) >= limit:
            break
    return out


def stats() -> dict:
    return dict(_payload().get("source", {}).get("stats", {}))