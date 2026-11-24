"""口径声明构造：所有排盘结果都必须携带，供报告层与审计层消费。"""

from __future__ import annotations

BAZI_ENGINE = "bazi-engine"
BAZI_ENGINE_VERSION = "0.1.0"

TAROT_ENGINE = "tarot-draw"
TAROT_ENGINE_VERSION = "1.0.0"  # 对应 tarot-skill draw.py 的行为版本

LATE_ZI_RULES = {
    "same_day": {
        "label": "夜子时（23:00-24:00 仍属当日）",
        "sect": 2,
        "note": "日柱取当日；时柱的时干按「次日日干」起子（子平夜子时派通行做法）。",
    },
    "next_day": {
        "label": "换日（23:00 起即属次日）",
        "sect": 1,
        "note": "日柱、时柱均按次日起算。",
    },
}

DEFAULT_OPTIONS = {
    "late_zi_rule": "same_day",
    # 真太阳时的**兜底默认**是关；但引擎在有出生地经度时会自动打开（见 bazi.engine
    # 的 _resolve_true_solar_time），并在 ruleset.true_solar_time_source 里写明是谁定的。
    "true_solar_time": False,
    "tz_offset_hours": 8.0,
}


def bazi_ruleset(late_zi_rule: str, true_solar_time: bool, tz_offset_hours: float,
                 true_solar_time_source: str = "explicit") -> dict:
    rule = LATE_ZI_RULES[late_zi_rule]
    return {
        "engine": BAZI_ENGINE,
        "version": BAZI_ENGINE_VERSION,
        "year_boundary": "lichun",
        "year_boundary_note": "以立春为界换年，不以正月初一。",
        "month_boundary": "solar_term",
        "month_boundary_note": "以十二节（立春/惊蛰/清明/立夏/芒种/小暑/立秋/白露/寒露/立冬/大雪/小寒）为界换月，精确到分钟。",
        "late_zi_rule": late_zi_rule,
        "late_zi_rule_label": rule["label"],
        "late_zi_rule_note": rule["note"],
        "true_solar_time": true_solar_time,
        "true_solar_time_source": true_solar_time_source,
        "true_solar_time_source_note": {
            "explicit": "调用方显式指定，程序未改动",
            "auto": "未指定时按出生地经度自动开启（有经度就该算）",
            "off": "未指定且无出生地经度，保持关闭",
        }.get(true_solar_time_source, true_solar_time_source),
        "tz_offset_hours": tz_offset_hours,
        "wuxing_weighting": "v1：天干各 1.0；地支藏干本气 1.0 / 中气 0.5 / 余气 0.25；月支整体 ×1.5",
        "day_pillar_policy": "儒略日连续 60 甲子（day_index = (JDN + 49) % 60）",
        "calendar_lib": "lunar_python",
    }



def tarot_ruleset() -> dict:
    return {
        "engine": TAROT_ENGINE,
        "version": TAROT_ENGINE_VERSION,
        "upstream": "daman-ovo-0404/tarot-skill (MIT) scripts/draw.py，未修改",
        "reproduce": "同一 seed + time_factor + spread + question 四者齐备才能逐字复现",
        "upright_rule": "位置标记 upright=1 时正位率 0.7，否则 0.6（上游设计，非缺陷）",
        "weighting": "大阿卡纳基础权重 60/28≈2.14；命中 time_factor 元素或大阿卡纳时 ×1.08；位置 key=1 亦触发大阿卡纳加权",
        "time_factor_rule": "morning=火/风，afternoon=水/土，night=大阿卡纳",
    }
