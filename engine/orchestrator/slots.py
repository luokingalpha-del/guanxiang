"""出生信息（槽位）与出生地查表。

M1 时期这些长在 `extract.py` 里，和"从自由文本里抠槽位"的正则混在一处。
产品改成选择式之后不再从文本抽取（用户在表单里选），所以：
抽取用的正则与追问文案全部删掉，只留真正被排盘用到的两样东西——`Slots` 与城市坐标。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Slots:
    birth_date: str | None = None          # YYYY-MM-DD
    hour: int | None = None                # 0-23，None = 未知
    minute: int = 0
    time_precision: str = "L3"             # L0/L1/L2/L3，见 engine/common/calendar.py
    gender: str | None = None              # male/female
    birthplace: str | None = None
    calendar_type: str = "solar"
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


def city_coords(name: str | None) -> dict | None:
    """城市名 → 星盘需要的出生地结构；查不到返回 None（由调用方决定降级）。"""
    if not name:
        return None
    coords = CITY_COORDS.get(name.strip())
    if not coords:
        return None
    return {"name": name, "latitude": coords[0], "longitude": coords[1],
            "tz_offset_minutes": 480}
