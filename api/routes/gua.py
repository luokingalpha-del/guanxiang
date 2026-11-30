"""起卦端点：POST /api/gua。

只算事实层（起卦记录 + 卦象结构 + 体用生克 + 不确定项），不生成解读。
界面拿到它就能显示「起卦声明卡 / 卦象事实卡」，模型解读走后续阶段（docs/50 P3）。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.schemas import GuaOut, GuaRequest
from engine.gua import record as gua_record

router = APIRouter(tags=["gua"])


@router.post("/gua", response_model=GuaOut)
def cast(req: GuaRequest) -> GuaOut:
    try:
        built = gua_record.build(gua_record.GuaRequest(
            method=req.method, when=req.when, place=req.place,
            numbers=req.numbers, throws=req.throws,
            true_solar_time=req.true_solar_time))
    except ValueError as error:
        # 起卦缺项一律 422：这类错误必须让用户看到"缺什么"，不能落成 500
        raise HTTPException(status_code=422, detail=str(error)) from error
    return GuaOut(record=built.to_dict())
