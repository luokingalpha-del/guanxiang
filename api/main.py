"""FastAPI 装配。

M1 只做问答主通道 + 会话读写 + 盘面/抽牌端点。没有账户体系：
会话 id 由前端存 localStorage，服务端只按 id 存取（`docs/09` §7）。
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes import (capability, chart, draw, feedback, followup, gua, knowledge, places,
                        questions, reading, report, session, synastry, synastry_reading,
                        transits)
from engine.common.errors import (ChartInputError, EngineUnavailableError,
                                  describe, error_payload)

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
    app.include_router(questions.router, prefix="/api")
    app.include_router(feedback.router, prefix="/api")
    app.include_router(synastry.router, prefix="/api")
    app.include_router(places.router, prefix="/api")
    app.include_router(gua.router, prefix="/api")
    app.include_router(followup.router, prefix="/api")
    app.include_router(synastry_reading.router, prefix="/api")
    app.include_router(capability.router, prefix="/api")
    app.include_router(knowledge.router, prefix="/api")
    # 行运位置层（`/api/astro/transits`）：挂在 astro 前缀下而不是并进 /api/chart，
    # 因为它是"本命盘 + 一个时刻"的另一张截面，不是同一张盘的第二个部分。
    app.include_router(transits.router, prefix="/api")

    @app.get("/api/health")
    def health() -> dict:
        from api.deps import writer_mode
        return {"ok": True, "service": "mingli-api", "writer": writer_mode()}

    @app.exception_handler(ChartInputError)
    async def chart_input_error(request: Request, exc: ChartInputError) -> JSONResponse:
        # 输入不足不是"故障"：422 + 指到字段 + 告诉用户改哪里。
        # 文案由 describe 统一给，路由里不再各自拼。
        return JSONResponse(status_code=422, content=describe(exc))

    @app.exception_handler(EngineUnavailableError)
    async def engine_unavailable(request: Request, exc: EngineUnavailableError) -> JSONResponse:
        log.error("engine unavailable on %s: %s", request.url.path, exc)
        return JSONResponse(status_code=503, content=describe(exc))

    @app.exception_handler(HTTPException)
    async def http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        """把 FastAPI 默认的 `{"detail": "..."}` 也收进同一份契约。

        否则同一个前端要处理两种形状：路由自己抛的 `detail` 字符串，
        与异常处理器给的五个键。会话不存在这类"普通失败"也该带 code。

        说明：这里只覆盖 `fastapi.HTTPException`（本项目路由抛的就是它）；
        路由表层面的 404（URL 都不匹配）仍由框架给默认形状——
        那种情况下前端拿到的是 `{"detail": "Not Found"}`，不属于产品错误。
        """
        code = {404: "not_found", 405: "method_not_allowed",
                422: "invalid_input"}.get(exc.status_code, "request_failed")
        message = exc.detail if isinstance(exc.detail, str) else "请求未能完成"
        return JSONResponse(status_code=exc.status_code,
                            content=error_payload(code, message,
                                                  retryable=exc.status_code >= 500))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content=describe(exc))

    return app


app = create_app()
