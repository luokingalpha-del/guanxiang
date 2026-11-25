"""把盘面压成"只含解读必需的字段"，因为整块 JSON 会发给第三方模型。

出站最小化在本项目里的**限度**必须先说清楚：

- 四柱（八字）与 农历三要素 + 时支（紫微）本身就是生辰的等价写法，任何懂历法的人
  都能反推。所以这里做的是"不发与解读无关的身份字段"，不是匿名化。
- 真正的收益只有两处，且都可核：
  1. 星盘的 `input` 块里有**出生地名字**与性别 —— 盘面已经包含它们的全部推导结果，
     提示词与锚点表都不引用，报告头由程序生成；
  2. 紫微的 `solar`（公历日期）不参与任何一条排盘规则，只是让模型能把生日复述一遍。

清单与逐字段说明见 `docs/17-出站数据清单.md`。
"""

from __future__ import annotations

from engine.common.birth import SOLAR_TIME_WARNING_PREFIX

# 紫微排盘实际用到的历法字段。少一个就会算错宫位，多一个就是白送身份信息。
ZIWEI_CALENDAR_KEYS = ("lunar", "year_ganzhi", "hour_branch", "hour_branch_index")

# 真太阳时事实里可以外发的字段。**不含**任何绝对时刻：
# 人话告警里的「钟表时间 14:30 → 真太阳时 14:19」是分钟级出生时刻，只有用户该看到。
_SOLAR_TIME_KEYS = ("applied", "affected_field", "total_correction_minutes", "direction",
                    "longitude_correction_minutes", "equation_of_time_minutes",
                    "branch_before", "branch_after", "changed_branch", "changed_day",
                    "accuracy_note")


def calendar_view(calendar: dict | None) -> dict:
    """紫微历法切片：只留排盘依据，丢掉公历日期与内部标记。"""
    if not calendar:
        return {}
    return {k: calendar[k] for k in ZIWEI_CALENDAR_KEYS if k in calendar}


def true_solar_time_view(chart: dict) -> dict | None:
    """校正量的结构化切片；没有校正过就返回 None（不占字段）。"""
    solar = chart.get("solar_time") or {}
    if not solar.get("applied"):
        return None
    return {k: solar[k] for k in _SOLAR_TIME_KEYS if k in solar}


def warnings_view(chart: dict) -> list[str]:
    """告警里去掉带着绝对时刻的那一条，其余原样保留。

    被去掉的那条不是"少给模型一个事实"，而是那条事实已经换成结构化版本，
    并且在 `true_solar_time_view` 里把取舍讲清楚（偏多少、是否跨时辰、影响哪个字段）。
    """
    return [w for w in chart.get("warnings") or []
            if not str(w).startswith(SOLAR_TIME_WARNING_PREFIX)]


def _solar_time_field(chart: dict) -> dict:
    """没有校正时**不出现**这个键——一个 null 字段只会让模型以为"校正过但未知"。"""
    facts = true_solar_time_view(chart)
    return {"true_solar_time": facts} if facts else {}
