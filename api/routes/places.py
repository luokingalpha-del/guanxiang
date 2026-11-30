"""地名联想：GET /api/places?q=昆山

为什么要一个接口而不是把城市表塞进前端包：表是 5285 条、1.9 MB（GeoNames，CC BY 4.0），
打进 JS 意味着用户为了填一个出生地先下载两兆；而且坐标口径必须只有一份——
前端一份、后端一份，迟早出现"界面显示昆山、排盘用了另一个昆山"。
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from api.schemas import PlacesOut
from engine.orchestrator.slots import search_places

router = APIRouter(tags=["places"])


@router.get("/places", response_model=PlacesOut)
def places(q: str = Query("", max_length=40),
           limit: int = Query(8, ge=1, le=20)) -> PlacesOut:
    return PlacesOut(items=search_places(q, limit=limit),
                     source="GeoNames cities1000（CC BY 4.0）")
