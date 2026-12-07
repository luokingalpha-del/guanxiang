"""请求/响应模型（Pydantic v2）。

这些模型是**唯一契约真源**：FastAPI 会把它们烘成 OpenAPI，
前端再用 `openapi-typescript` 生成 TS 类型。所以字段名一旦定下，
两端就不该各自手写一份。

刻意保持扁平：M1 不做嵌套盘面，前端要完整盘面数据就调 `/api/chart`。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# 浏览器本地生成的匿名 id（不是账户）。限制字符集与长度，否则它可以被当成
# 任意字符串载体塞进库/日志里；也不接受空串——空串会让所有"没登录"的人共用一个历史。
CLIENT_PATTERN = r"^[A-Za-z0-9_-]{8,64}$"


class SessionCreate(BaseModel):
    slots: dict[str, Any] | None = Field(
        default=None, description="可选的初始槽位（已有出生信息时先塞进来）")
    client: str | None = Field(
        default=None, pattern=CLIENT_PATTERN,
        description="浏览器本地状态 id（匿名，用于串起同一个人的历史与反馈）")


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


class GuaRequest(BaseModel):
    """起卦请求（梅花易数）。

    三个字段都是"用户给了什么"，服务端**不补默认值**：缺起卦时间就报错，
    缺摇卦记录就报错——起卦是唯一一次性的输入，补一个默认等于换了另一卦。
    """

    method: Literal["时间卦", "数字卦", "摇卦"]
    when: str | None = Field(default=None, description="起卦时间，如 2026-11-30 15:22")
    place: str | None = Field(default=None, description="起卦地点（市/区县名）")
    numbers: list[int] | None = Field(default=None, description="数字卦：2 个或 3 个数")
    throws: list[int] | None = Field(default=None,
                                     description="摇卦：6 次结果（6/7/8/9），自下而上")
    true_solar_time: bool = True


class GuaOut(BaseModel):
    record: dict[str, Any]


class ChartRequest(BaseModel):
    slots: dict[str, Any]
    kinds: list[Literal["bazi", "ziwei", "astro"]] = ["bazi", "ziwei", "astro"]


class ChartOut(BaseModel):
    kind: str
    summary: str
    chart: dict[str, Any]
    # 出生地的解析结果（链路/经纬度/是否估算/是否有同名地）。
    # 界面必须能显示"这张盘是按哪个地方算的"——不然用户没法判断选错没有。
    place: dict[str, Any] | None = None
    # 引擎算出来的注意事项（晚子时口径、闰月归属、真太阳时精度…）。
    # 引擎一直在产这些字符串，界面从没显示——等于白算。
    warnings: list[str] = []
    view: dict[str, Any] | None = Field(
        default=None, description="可直接渲染的视图模型（宫位坐标/轮盘角度），见 api/viewmodel.py")


class SynastryIn(BaseModel):
    """合盘入参：两个人的排盘入参（与 `/api/chart` 的 slots 同形）。

    刻意不接受"只给一半"的写法：缺生日/性别就 422，不做补全也不做猜测——
    与单盘那条"不允许模型自行推算"是同一条约束（docs/35）。
    """

    a: dict[str, Any] = Field(description="甲方：birth_date/hour/gender/birthplace…")
    b: dict[str, Any] = Field(description="乙方：同上")
    labels: list[str] | None = Field(
        default=None, max_length=2, description="显示用标签，默认「甲方/乙方」")
    kinds: list[Literal["bazi", "ziwei", "astro"]] = ["bazi", "astro", "ziwei"]
    # 解读侧重：合盘不像单人盘那样有"想问什么"，只按"从哪一面对起"分流。
    #
    # 与 `ReadingIn.focus`（看哪个**生活方向**）**不是同一套取值**，别把
    # career/love/academic 那套搬进来：合盘的 focus 只决定"以哪张盘为主"，
    # 白名单与 `engine/orchestrator/synastry_reading.py::FOCUS_TEXT` 一一对应
    # （那边 `FOCUS_TEXT.get(focus, ...)` 的兜底也不是"任意值可用"）。
    focus: Literal["overall", "bazi", "astro", "ziwei"] = "overall"


class SynastryOut(BaseModel):
    """合盘的确定性结果。

    `score` 恒为 null 且带 `score_absent_reason`：这个字段留着并写明原因，
    比"没有这个字段"更难被下游误用（docs/35 §1）。
    """

    chart_source: str
    ruleset: dict[str, Any]
    result: dict[str, Any]


class ZodiacSynastryIn(BaseModel):
    """星座合盘：只有两个星座名，连日期都不需要（日期区间→星座是前端/后端查表的事）。"""
    a: str
    b: str
    labels: list[str] | None = Field(default=None, max_length=2)


class ZodiacSynastryOut(BaseModel):
    chart_source: str
    ruleset: dict
    result: dict


class PlacesOut(BaseModel):
    """地名联想：给"出生地"输入框用。查不到的写法原样返回空列表，不猜。"""
    items: list[dict]
    source: str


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

    mode: Literal["chart", "zodiac", "tarot", "gua"]
    slots: dict[str, Any] = Field(default_factory=dict,
                                  description="chart: 生辰+性别+城市；zodiac: 只需 birth_date")
    zodiac_sign: str | None = Field(default=None, description="不填则按 birth_date 推断")
    # 六个方向：`academic`（学业：升学/考试/求学/专业选择）与 `study`
    # （学习成长：偏个人成长）是两个方向，不合并。白名单而不是任意字符串——
    # 下游按 focus 分桶（engine/reading/feedback.py:focus_stats）并按 focus 出
    # 塔罗问题卡（engine/tarot/questions.py:CARDS）；放进任意字符串等于
    # "看起来支持，实际空转"。
    focus: Literal["overall", "career", "love", "money", "academic", "study"] = "overall"
    question: str = Field(default="", max_length=200,
                          description="tarot 自由输入的问题；用问题卡时可留空，由 card_id 决定")
    card_id: str | None = Field(
        default=None,
        description="tarot 问题卡的 id。给了就以卡片文案为问题，并按其深度决定牌阵")
    tier: Literal["quick", "standard", "deep"] = "standard"
    systems: list[Literal["bazi", "ziwei", "astro"]] | None = Field(
        default=None,
        description=("这次要看哪几套盘。不给 = 按入口默认（chart 三盘、zodiac 只太阳星座）。"
                     "生辰测算传 ['bazi','ziwei']（星盘不该混进来）；"
                     "星座补了生辰后传 ['astro'] 升级成本命盘。"))
    client: str | None = Field(
        default=None, pattern=CLIENT_PATTERN,
        description="浏览器本地状态 id（匿名，用于串起同一个人的历史与反馈）")
    # 起卦参数（gua）：{method, when, place, numbers, throws}。
    # 用 dict 而不是再拆五个字段：起卦方式决定哪几个字段有意义，
    # 拆成平铺字段就会出现"时间卦却带了 throws"这种半真半假的请求。
    gua: dict[str, Any] | None = Field(
        default=None, description="gua: {method, when, place, numbers, throws}")


class FeedbackIn(BaseModel):
    """一条建议的落地反馈。只回答"做没做"，不回答"准不准"。"""

    session_id: str = Field(min_length=1, max_length=64)
    item_index: int = Field(ge=0, le=20,
                            description="建议在报告「破局」段里的序号（0 起）")
    verdict: Literal["done", "partial", "not_done", "fit", "off", "think"]
    target: Literal["suggestion", "card"] = Field(
        default="suggestion",
        description="反馈对象：破局段的建议，还是主题卡（docs/46）")
    note: str | None = Field(default=None, max_length=120)
    client: str | None = Field(default=None, pattern=CLIENT_PATTERN)


class FeedbackOut(BaseModel):
    session_id: str
    item_index: int
    verdict: str
    note: str | None = None
    updated_at: str | None = None


class CarryoverOut(BaseModel):
    """「承接上次」：上次的建议 + 你的标记 + 这次先看哪块。"""

    has_data: bool = False
    summary: dict[str, Any] = Field(default_factory=dict)
    last_session: dict[str, Any] | None = None
    advice: list[dict[str, Any]] = Field(default_factory=list)
    # 主题卡（docs/47）：上次的卡 + 标记 + 这次要避开/写深的主题
    last_cards: list[dict[str, Any]] = Field(default_factory=list)
    avoid_themes: list[str] = Field(default_factory=list)
    deeper_themes: list[str] = Field(default_factory=list)
    next_focus: str = "overall"
    ranking: list[dict[str, Any]] = Field(default_factory=list)



class RegionsOut(BaseModel):
    """省市区三级行政区划树（AreaCity，MIT）。给界面的三级下拉用。"""
    source: dict[str, Any]
    provinces: list[dict[str, Any]]


class TransitsIn(BaseModel):
    """行运位置层入参：与本命盘同形的出生信息 + 一个可选时刻。

    `slots` 刻意保持 `dict`（与 `ChartRequest` 一样）：出生信息只有一套字段定义，
    在这里再声明一遍就等于有了第二个真源，`/api/chart` 与这里的字段迟早漂开——
    那类漂移不会报错，只会安静地按另一套字段排盘。

    `when` 留空＝"此刻"。**不留服务端默认字符串**：见 `api/routes/transits.py`，
    现在是一个绝对时刻，必须带时区给引擎，否则就得猜出生地今天有没有夏令时。
    """

    slots: dict[str, Any]
    when: str | None = Field(
        default=None,
        description="行运时刻，'YYYY-MM-DD' 或 'YYYY-MM-DD HH:MM'（当地民用时）；留空＝此刻")
    tz_offset_minutes: int | None = Field(
        default=None,
        description="该行运时刻的 UTC 偏移（分钟）。留空按 IANA 历史规则算，"
                    "算不出来才退回本命盘输入里的固定偏移（并写进 warnings）")


class TransitsOut(BaseModel):
    """行运位置层响应：**引擎返回什么就透出什么**，路由层不重算、不改名、不裁剪。

    键集合与 `engine/astro/transits.py::transits` 的返回值逐字对应
    （`tests/test_transits_api.py` 直接拿引擎输出比整份响应）。
    `warnings` 单独一层而不是塞进 `ruleset`：口径是"这一层怎么算"，
    警告是"这一次算得哪里不牢"，两者混在一起，读者会把退化提示当成口径说明。
    """

    transit_source: str
    layer: str
    when: dict[str, Any]
    natal: dict[str, Any]
    planets: list[dict[str, Any]]
    targets: list[dict[str, Any]] = Field(
        default_factory=list,
        description="本命相位点简表（十行星 + 北交点 + 上升/天顶）。"
                    "沿用引擎的键名 targets：改叫 points 就要在前端再翻译一次")
    aspects: list[dict[str, Any]]
    ruleset: dict[str, Any]
    note: str
    warnings: list[str]
