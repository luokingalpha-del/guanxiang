"""地名相关接口：`GET /api/places`（搜索）、`GET /api/regions`（省市区三级树）。

为什么把区划树整体发给前端、而不是每级一个接口：
树是 3209 个区县、不到 300 KB（压缩后约 60 KB），一次拉完就能做三级联动，
下拉切换零延迟；每级一个接口意味着用户每点一次都要转圈，而选出生地本来就很烦。

为什么前端不内嵌这份数据：它是数据不是代码（AreaCity MIT，见 `THIRD_PARTY.md`），
内嵌进 JS 等于把许可证与更新周期一起冻住；而且区划表与坐标口径必须只有一份。
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from api.schemas import PlacesOut, RegionsOut
from engine.orchestrator import regions as regions_engine
from engine.orchestrator.slots import search_places

router = APIRouter(tags=["places"])


@router.get("/places", response_model=PlacesOut)
def places(q: str = Query("", max_length=40),
           limit: int = Query(8, ge=1, le=30)) -> PlacesOut:
    """地名搜索：先给行政区划（带省市链路），再补 GeoNames 的别名结果。

    顺序有讲究：区划结果带完整链路（「湖南省 娄底市 新化县」），用户一眼能确认；
    GeoNames 结果常常只有一个名字甚至只有罗马字，拿它排在前面会让人选错。
    """
    text = (q or "").strip()
    items: list[dict] = []
    seen: set[str] = set()
    for hit in regions_engine.search(text, limit=limit):
        label = hit["label"]
        if label in seen:
            continue
        seen.add(label)
        items.append({
            "label": label,
            "name": hit["name"],
            "province": hit["province"],
            "lat": hit["latitude"],
            "lon": hit["longitude"],
            "source": "regions",
            "approximate": hit["approximate"],
        })
    for hit in search_places(text, limit=limit):
        label = hit["label"]
        if label in seen:
            continue
        seen.add(label)
        items.append({**hit, "source": "geonames"})
        if len(items) >= limit:
            break
    return PlacesOut(items=items[:limit],
                     source="AreaCity（MIT）+ GeoNames cities1000（CC BY 4.0）")


@router.get("/regions", response_model=RegionsOut)
def regions() -> RegionsOut:
    payload = regions_engine.tree()
    return RegionsOut(source=payload["source"], provinces=payload["provinces"])
