"""盘面端点：POST /api/chart。

返回完整盘面 JSON（前端渲染用）。问答事件里的 `chart` 只带摘要，
因为把整张盘塞进每一次 SSE 既浪费带宽，也容易让前端误以为那是"解读数据"。

## `?flying=1`：为什么是查询开关，不是新端点

宫干飞化是飞星派图层，必须"按需才出现"。两种接法都想过：

- 新开 `GET /api/chart/{…}/flying`：本仓库没有"按 id 取盘"的路由，盘面也不落库
  （会话里存的是生成当时的 chart 快照，报告页只搬运不重算）。要开这条路，
  得先发明一套盘面 id 或让 GET 再带一遍生辰槽位——那是新契约，
  与现有 `POST + body` 的路由风格不一致，还会多出一份"同一张盘两条 URL"的复现歧义。
- `POST /api/chart?flying=1`：请求体一个字节都不动，开关落在"这次请求问什么"上，
  与"盘面是什么"分开。默认不传 → 引擎不挂图层 → 响应与改动前逐字节相同
  （`tests/test_ziwei_flying_view.py::test_default_response_is_byte_identical_to_baseline`）。

选后者：它把"可选图层"这件事表达成请求参数，而不是又一个资源。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from api.deps import get_engines
from api.schemas import ChartOut, ChartRequest
from api.viewmodel import view_for
from engine.orchestrator.regions import resolve as resolve_region
from engine.orchestrator.slots import Slots, city_coords
from engine.orchestrator.summary import SUMMARY
from engine.ziwei.liunian import attach_liunian

router = APIRouter(tags=["chart"])

FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
          "birthplace", "calendar_type", "is_leap_month")


@router.post("/chart", response_model=list[ChartOut])
def build_charts(
    req: ChartRequest,
    flying: bool = Query(
        default=False,
        description="紫微宫干飞化（飞星派图层）。默认关：不传时 payload 与视图都不多一个键",
    ),
) -> list[ChartOut]:
    slots = Slots(**{k: v for k, v in req.slots.items() if k in FIELDS})
    if not slots.birth_date or not slots.gender:
        raise HTTPException(status_code=422,
                            detail="缺出生日期或性别；排盘不做猜测")
    place = _place_note(slots.birthplace)
    out: list[ChartOut] = []
    for kind in req.kinds:
        # 不在这里 try/except：ChartInputError 由 api/main.py 的处理器统一转成
        # 契约形状（code/field/retryable/message/hint）。早先这里自己拼 detail 字符串，
        # 于是 /api/chart 与 /api/reading 对同一件事有两种说法。
        #
        # 开关只对紫微有意义：飞化读的是十二宫宫干，八字/星盘没有这一层，
        # 传了也不该静默"给点什么"——所以直接不传，让引擎走它本来的路。
        options = {"flying_sihua": True} if (flying and kind == "ziwei") else None
        chart = get_engines().build(kind, slots, options=options)
        if kind == "ziwei":
            # 紫微盘附今天的流年（幂等）。理由：流年命宫/十二宫/四化早就在算、也一直在给
            # 模型看（prompt_view 有 liunian），但视图层从没发出去，导致"报告谈流年、
            # 盘面查不到"。融合层（engine/fusion/contracts.py）也是在这里补的，同一份逻辑。
            chart = attach_liunian(chart)
        out.append(ChartOut(kind=kind, summary=SUMMARY[kind](chart), chart=chart,
                            view=view_for(kind, chart), place=place,
                            warnings=[str(item) for item in (chart.get("warnings") or [])]))
    return out


def _place_note(birthplace: str | None) -> dict:
    """出生地解析结果，给界面显示"这张盘按哪个地方算的"。

    为什么值得单独一路返回：这类 bug 的伤害是**静默**的——
    「开平」解析成河北唐山而不是广东江门、「高雄」拿到台北的经纬度，
    盘照样算得出来，只是算的是另一个地方。用户看不到出生地就无法发现。
    所以三种状态都必须显式：解析成功（带链路与坐标来源）、按上级估算、查不到。
    """
    typed = (birthplace or "").strip()
    place = city_coords(birthplace) if typed else None
    if place is None:
        return {"resolved": False, "typed": typed,
                "reason": "查不到可用坐标（经纬度）",
                "consequence": "八字少了真太阳时校正，星盘无法计算（没有经纬度就没有上升点与宫位）"}
    return {
        "resolved": True,
        "typed": typed,
        "label": place.get("label") or place.get("name") or typed,
        "latitude": place.get("latitude"),
        "longitude": place.get("longitude"),
        "source": place.get("source"),
        "approximate": bool(place.get("approximate")),
        "ambiguous": int(place.get("ambiguous") or 0),
        "alternatives": place.get("alternatives") or [],
    }
