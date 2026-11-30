"""历史时区与夏令时：UTC 偏移必须按**出生日期**算，不能钉死 +08:00。

为什么必须有这一层
------------------
中国 1986–1991 年实行夏令时（每年 4 月中旬到 9 月中旬，钟表时间 +09:00），
香港、台湾历史上也有过 DST 与变更。此前 `engine/orchestrator/slots.py::city_coords()`
把偏移写死 480 分钟，于是那几个夏天出生的人拿到的是：

- **星盘**：儒略日差 1 小时 → 上升、天顶、宫头整体偏约 15°，整盘宫位错位；
- **八字/紫微**：真太阳时的「经度差」项按 tz=8 算，与 tz=9 差整整 60 分钟
  （`engine/common/calendar.py:132`），时柱、命宫、时柱十神、神煞都可能翻转；
- 而报告**看起来完全正常**——静默、合理、无法察觉，正是最危险的一类错误。

数据源与取舍
------------
用 IANA tz database，通过 `tzdata` 包（Apache-2.0；IANA 数据本身公有领域）。
不手工维护"中国 5 个夏令时年份"的表：手工表会漏（香港 1941、日本 1948–1951 都要覆盖）、
会记错起止日，且逐年陈旧。依赖理由与许可证记在 `requirements.txt`。

边界（刻意不做的事）
--------------------
- **不猜**：地名看不出时区就返回 None，不回落到"中国默认 +8"。
- **不静默选**：本地时刻落在夏令时切换窗口（不存在 / 出现两次）时，抛
  `ChartInputError` 让用户确认，而不是替他在两个偏移里挑一个。
- **不覆盖用户显式给的偏移**：调用方明确写了 `tz_offset_minutes` 就按它算，
  只把"历史正确值"以 warning 形式说出来——有人出生证明上记的是标准时，
  静默覆盖等于替他改出生时间。
"""

from __future__ import annotations

from datetime import datetime, timezone as _timezone

# 大陆全境在 IANA 上都是 Asia/Shanghai（新疆亦用北京时，物理时差由真太阳时校正处理）。
# 港澳台各有自己的 IANA 区，历史规则不同（香港 1941、台湾 1979 前都有过 DST）。
DEFAULT_ZONE_CN = "Asia/Shanghai"
ZONE_BY_PLACE = {
    "香港": "Asia/Hong_Kong", "澳门": "Asia/Macau", "澳門": "Asia/Macau",
    "台北": "Asia/Taipei", "新北": "Asia/Taipei", "桃园": "Asia/Taipei",
    "台中": "Asia/Taipei", "台南": "Asia/Taipei", "高雄": "Asia/Taipei",
}


def zone_for_place(place: dict | None) -> str | None:
    """出生地 → IANA 时区名；认不出就返回 None（不猜）。"""
    place = place or {}
    zone = place.get("tz") or place.get("timezone")
    if isinstance(zone, str) and zone.strip():
        return zone.strip()
    name = (place.get("name") or "").strip()
    if name in ZONE_BY_PLACE:
        return ZONE_BY_PLACE[name]
    return None


def _minutes(td) -> int:
    return int(round(td.total_seconds() / 60))


def _label(minutes: int) -> str:
    sign = "+" if minutes >= 0 else "-"
    minutes = abs(minutes)
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def resolve_offset(zone: str, local_dt: datetime) -> dict:
    """给定 IANA 区与**当地钟表时间**，算这一刻的真实 UTC 偏移。

    `fold`：PEP 495 用它在"重复出现的一小时"里区分第一次与第二次出现。
    `ambiguous`：该时刻在本地出现两次（夏令时结束，钟表回拨）。
    `nonexistent`：该时刻在本地不存在（夏令时开始，钟表前拨跳过一小时）。
    两种情况都返回 `candidates`，由调用方决定，不在这里替他选。
    """
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        tz = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise LookupError(f"未知时区：{zone}（本机 IANA 数据不可用？需装 tzdata）") from exc

    first = local_dt.replace(tzinfo=tz, fold=0)
    second = local_dt.replace(tzinfo=tz, fold=1)
    off_first, off_second = _minutes(first.utcoffset()), _minutes(second.utcoffset())

    ambiguous = off_first != off_second
    # 不存在的本地时刻：带 tzinfo 换算回 UTC 再换回来，落不回原值
    round_trip = first.astimezone(_timezone.utc).astimezone(tz).replace(tzinfo=None)
    nonexistent = round_trip != local_dt

    candidates = []
    for fold, offset in ((0, off_first), (1, off_second)):
        if any(c["offset_minutes"] == offset for c in candidates):
            continue
        probe = local_dt.replace(tzinfo=tz, fold=fold)
        candidates.append({"offset_minutes": offset, "label": _label(offset),
                           "is_dst": bool(probe.dst())})

    return {
        "zone": zone,
        "offset_minutes": off_first,
        "offset_label": _label(off_first),
        "is_dst": bool(first.dst()),
        "ambiguous": ambiguous,
        "nonexistent": nonexistent,
        "candidates": candidates,
    }


def choose_candidate(resolved: dict, resolution: str) -> dict:
    """按用户答复（`dst` / `standard`）在候选偏移里取一个。"""
    want_dst = resolution == "dst"
    for cand in resolved.get("candidates") or []:
        if bool(cand.get("is_dst")) == want_dst:
            return cand
    # 兜底：候选里没有对应性质的一项（例如两种偏移都不是 DST）→ 取第一个并保持可解释
    return (resolved.get("candidates") or [{"offset_minutes": resolved["offset_minutes"],
                                            "label": resolved["offset_label"],
                                            "is_dst": resolved.get("is_dst", False)}])[0]
