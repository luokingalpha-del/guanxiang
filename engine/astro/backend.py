"""占星后端适配层。

**唯一允许 `import swisseph` 的文件。** 上层（`engine.py`、解读层、测试）只认
`AstroBackend` 协议，因此换后端（`moira-astro` / `astronomy-engine`）不需改上层。

这条隔离是 AGPL 裁定的配套条件：把 copyleft 依赖关进一个文件，日后要闭源时替换范围可控。
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from engine.common.errors import EngineUnavailableError


class BackendCalculationError(Exception):
    """后端算不出来（极圈内的 Placidus、非法历日等）。不是输入错误，是后端能力边界。"""


class AstroBackend(Protocol):
    name: str

    def julian_day(self, dt_utc: datetime) -> float: ...

    def positions(self, jd: float, names: tuple[str, ...]) -> dict[str, dict]: ...

    def houses(self, jd: float, lat: float, lon: float, system: str) -> tuple[list[float], dict]: ...

    def ephemeris_in_use(self) -> str: ...


class SwissEphemerisBackend:
    """pyswisseph 实现。注意：报告里必须如实写明实际使用的星历（见 `ephemeris_in_use`）。"""

    name = "swisseph"

    BODIES = {
        "太阳": "SUN", "月亮": "MOON", "水星": "MERCURY", "金星": "VENUS",
        "火星": "MARS", "木星": "JUPITER", "土星": "SATURN",
        "天王星": "URANUS", "海王星": "NEPTUNE", "冥王星": "PLUTO",
        "北交点": "TRUE_NODE",
    }

    def __init__(self, ephe_path: str | None = None) -> None:
        self._swe = self._import()
        if ephe_path:
            self._swe.set_ephe_path(ephe_path)
        self._ephe_path = ephe_path

    @staticmethod
    def _import():
        try:
            import swisseph as swe  # noqa: PLC0415  —— 唯一允许出现的位置
        except Exception as exc:  # pragma: no cover - 环境问题
            raise EngineUnavailableError(
                "astro", f"未安装 pyswisseph（{exc}）"
            ) from exc
        return swe

    # ------------------------------------------------------------ 协议实现

    def julian_day(self, dt_utc: datetime) -> float:
        hour = dt_utc.hour + dt_utc.minute / 60 + dt_utc.second / 3600
        return self._swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour)

    def positions(self, jd: float, names: tuple[str, ...]) -> dict[str, dict]:
        swe = self._swe
        flags = swe.FLG_SWIEPH | swe.FLG_SPEED
        out: dict[str, dict] = {}
        for name in names:
            if name == "南交点":
                north = out.get("北交点")
                if north is None:
                    north = self.positions(jd, ("北交点",))["北交点"]
                out["南交点"] = {
                    "lon": (north["lon"] + 180.0) % 360.0,
                    "lat": -north["lat"],
                    "dist": north["dist"],
                    "speed": north["speed"],
                }
                continue
            attr = self.BODIES.get(name)
            if attr is None:
                raise BackendCalculationError(f"未知天体：{name}")
            try:
                xx, _ = swe.calc_ut(jd, getattr(swe, attr), flags)
            except Exception as exc:
                raise BackendCalculationError(f"{name} 位置计算失败：{exc}") from exc
            out[name] = {
                "lon": xx[0] % 360.0,
                "lat": xx[1],
                "dist": xx[2],
                "speed": xx[3],
            }
        return out

    def houses(self, jd: float, lat: float, lon: float, system: str) -> tuple[list[float], dict]:
        from engine.astro.constants import HOUSE_SYSTEMS

        spec = HOUSE_SYSTEMS.get(system)
        if spec is None:
            raise BackendCalculationError(f"未知宫制：{system}")
        try:
            cusps, ascmc = self._swe.houses_ex(jd, lat, lon, spec["code"].encode("ascii"))
        except Exception as exc:
            raise BackendCalculationError(f"{spec['name']} 在此纬度无解：{exc}") from exc
        return [float(c) % 360.0 for c in cusps], {
            "asc": float(ascmc[0]) % 360.0,
            "mc": float(ascmc[1]) % 360.0,
            "armc": float(ascmc[2]) % 360.0,
            "vertex": float(ascmc[3]) % 360.0,
        }

    def ephemeris_in_use(self) -> str:
        """SWIEPH 在没有 .se1 文件时会静默退回内置 Moshier——必须如实上报。"""
        swe = self._swe
        try:
            _, retflag = swe.calc_ut(self.julian_day(datetime(2000, 1, 1, 12)), swe.SUN,
                                     swe.FLG_SWIEPH)
        except Exception:  # pragma: no cover
            return "unknown"
        if retflag & swe.FLG_JPLEPH:
            return "jpl"
        if retflag & swe.FLG_MOSEPH:
            return "moshier"
        if retflag & swe.FLG_SWIEPH:
            return "swisseph"
        return "unknown"


_BACKENDS = {"swisseph": SwissEphemerisBackend}


def get_backend(name: str = "swisseph", **kwargs) -> AstroBackend:
    factory = _BACKENDS.get(name)
    if factory is None:
        raise EngineUnavailableError("astro", f"未知后端：{name}（可选：{', '.join(_BACKENDS)}）")
    return factory(**kwargs)


def available(name: str = "swisseph") -> bool:
    try:
        get_backend(name)
        return True
    except Exception:
        return False
