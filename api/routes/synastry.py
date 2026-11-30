"""合盘：两个人的盘交叉（纯确定性，不调模型）。

为什么这个路由里没有 writer、没有 SSE、没有会话：
合盘的第一步是**算清两张盘的关系**，这一步不该有语言模型的份——
一旦让模型"顺便判断一下合不合"，输出就不再可复现，也不再有可核对的边界。
解读层（如果要）是下一步，而且必须只读这里给出的行（docs/35）。

入参与 `/api/chart` 同形（slots 字典），因此前端不必学两种数据形状；
内部走同一条 `RealEngines.payload` 转换，避免"合盘用的时区口径与单盘不同"
这种最难查的漂移。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.deps import get_engines
from api.schemas import SynastryIn, SynastryOut, ZodiacSynastryIn, ZodiacSynastryOut
from engine.orchestrator.slots import Slots
from engine.synastry import build_synastry, build_zodiac_synastry

router = APIRouter(tags=["synastry"])

FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
          "birthplace", "calendar_type")


def _payload(raw: dict, who: str) -> dict:
    """一方 → 引擎入参。缺关键项直接 422，指到具体字段。"""
    if not isinstance(raw, dict):
        raise HTTPException(status_code=422, detail=f"{who}的入参必须是对象")
    slots = Slots(**{k: v for k, v in raw.items() if k in FIELDS})
    if not slots.birth_date:
        raise HTTPException(status_code=422, detail=f"{who}缺出生日期；合盘不做猜测")
    if not slots.gender:
        raise HTTPException(status_code=422, detail=f"{who}缺性别；命盘按性别定大运方向")
    return get_engines().payload(slots)


@router.post("/synastry", response_model=SynastryOut)
def synastry(req: SynastryIn) -> SynastryOut:
    payload_a = _payload(req.a, "甲方")
    payload_b = _payload(req.b, "乙方")
    labels = req.labels or ["甲方", "乙方"]
    if len(labels) != 2:
        raise HTTPException(status_code=422, detail="labels 必须是两个标签")
    result = build_synastry(payload_a, payload_b, labels=(labels[0], labels[1]),
                            kinds=tuple(req.kinds))
    return SynastryOut(chart_source="engine", ruleset=result["ruleset"], result=result)


@router.post("/synastry/zodiac", response_model=ZodiacSynastryOut)
def zodiac_synastry(req: ZodiacSynastryIn) -> ZodiacSynastryOut:
    """星座合盘：两个太阳星座交叉。

    刻意**不调模型**：能算的只有四件事（星座距离/元素/形态/阴阳），
    它们已经在差异表里逐行可核对；再让模型把它读成三段话，
    只会在 1/12 精度的数据上加一层没有依据的语气。
    """
    labels = req.labels or ["甲方", "乙方"]
    if len(labels) != 2:
        raise HTTPException(status_code=422, detail="labels 必须是两个标签")
    try:
        result = build_zodiac_synastry(req.a, req.b,
                                       labels=(labels[0], labels[1]))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ZodiacSynastryOut(chart_source="zodiac-table",
                            ruleset=result["ruleset"], result=result)
