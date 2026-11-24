"""FastAPI 装配。

M1 只做问答主通道 + 会话读写 + 盘面/抽牌端点。没有账户体系：
会话 id 由前端存 localStorage，服务端只按 id 存取（`docs/09` §7）。
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes import chart, draw, reading, report, session
from engine.common.errors import ChartInputError, EngineUnavailableError

log = logging.getLogger("api")


def create_app() -> FastAPI:
    app = FastAPI(
        title="命理问答 API",
        version="0.1.0",
        description="一问一答式命理分析：排盘由确定性引擎完成，模型只做解读。",
    )

    origins = [o for o in (os.environ.get("CORS_ORIGINS")
                           or "http://localhost:3000,http://127.0.0.1:3000").split(",") if o]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Session-Id"],
    )

    app.include_router(session.router, prefix="/api")
    app.include_router(chart.router, prefix="/api")
    app.include_router(draw.router, prefix="/api")
    app.include_router(reading.router, prefix="/api")
    app.include_router(report.router, prefix="/api")

    @app.get("/api/health")
    def health() -> dict:
        from api.deps import writer_mode
        return {"ok": True, "service": "mingli-api", "writer": writer_mode()}

    @app.exception_handler(ChartInputError)
    async def chart_input_error(request: Request, exc: ChartInputError) -> JSONResponse:
        return JSONResponse(status_code=422, content={
            "code": "chart_input_error",
            "message": "当前无法正式排盘：出生信息有问题。我不猜，也不会让模型替它算。",
            "retryable": True,
            "problems": getattr(exc, "problems", []),
        })

    @app.exception_handler(EngineUnavailableError)
    async def engine_unavailable(request: Request, exc: EngineUnavailableError) -> JSONResponse:
        return JSONResponse(status_code=503, content={
            "code": "engine_unavailable",
            "message": str(exc),
            "retryable": True,
        })

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content={
            "code": "internal", "message": "服务端出了点问题，已记录", "retryable": True})

    return app


app = create_app()
