"""请求/响应模型（Pydantic v2）。

这些模型是**唯一契约真源**：FastAPI 会把它们烘成 OpenAPI，
前端再用 `openapi-typescript` 生成 TS 类型。所以字段名一旦定下，
两端就不该各自手写一份。

刻意保持扁平：M1 不做嵌套盘面，前端要完整盘面数据就调 `/api/chart`。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    slots: dict[str, Any] | None = Field(
        default=None, description="可选的初始槽位（已有出生信息时先塞进来）")


class SessionOut(BaseModel):
    id: str
    state: str
    slots: dict[str, Any]
    charts: list[str] = Field(default_factory=list, description="已缓存盘面模块名")
    domain: str | None = None


class MessageOut(BaseModel):
    id: int
    role: str
    text: str
    events: list[dict] | None = None
    created_at: str


class SessionDetail(SessionOut):
    messages: list[MessageOut] = Field(default_factory=list)


class ChatRequest(BaseModel):
    session_id: str
    text: str = Field(min_length=1, max_length=2000)
    mode: Literal["pro", "fun"] = "pro"


class ChartRequest(BaseModel):
    slots: dict[str, Any]
    kinds: list[Literal["bazi", "ziwei", "astro"]] = ["bazi", "ziwei", "astro"]


class ChartOut(BaseModel):
    kind: str
    summary: str
    chart: dict[str, Any]
    view: dict[str, Any] | None = Field(
        default=None, description="可直接渲染的视图模型（宫位坐标/轮盘角度），见 api/viewmodel.py")


class DrawRequest(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    spread: Literal["single", "three", "diamond", "moon", "horseshoe", "celtic"] = "three"
    seed: int | None = Field(default=None, ge=0,
                             description="留空则引擎随机；给出则用于复现")
    time_factor: Literal["morning", "afternoon", "night"] | None = None


class DrawOut(BaseModel):
    seed: int
    time_factor: str
    spread: str
    question: str
    cards: list[dict[str, Any]]
    reproduce_url: str


class ErrorOut(BaseModel):
    code: str
    message: str
    retryable: bool = True


class ReadingIn(BaseModel):
    """选择式解读的入口参数。缺什么就 422，不做追问、不做猜测。"""

    mode: Literal["chart", "zodiac", "tarot"]
    slots: dict[str, Any] = Field(default_factory=dict,
                                  description="chart: 生辰+性别+城市；zodiac: 只需 birth_date")
    zodiac_sign: str | None = Field(default=None, description="不填则按 birth_date 推断")
    focus: Literal["overall", "career", "love", "money", "study"] = "overall"
    question: str = Field(default="", max_length=200,
                          description="tarot 自由输入的问题；用问题卡时可留空，由 card_id 决定")
    card_id: str | None = Field(
        default=None,
        description="tarot 问题卡的 id。给了就以卡片文案为问题，并按其深度决定牌阵")
    tier: Literal["quick", "standard", "deep"] = "standard"
