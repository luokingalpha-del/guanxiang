"""M1 的"假模型"与真实引擎适配。

M1 的验收目标是**对话骨架**，不是模型表现。所以：

- `ReplayWriter` 用录制好的答案代替 LLM，让骨架可以被确定性地测试；
- `ScriptedEngines` 记录引擎调用次数，用来断言"追问不重排"这条产品规则；
- `RealEngines` 才是生产用的适配器，M1 只在冒烟与联调时用。

把"写手"和"引擎"都做成可注入，是为了不把测试需求写进业务代码（不加 flag、不加 if DEBUG）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Protocol

from engine.common.errors import EngineUnavailableError


@dataclass
class Answer:
    """一次回复的三段内容。advice 必须带 when/do/verify（docs/09 §5.3）。"""

    verdict: str
    reason: str
    advice: list[dict] = field(default_factory=list)
    question: str = ""

    def advice_text(self) -> str:
        lines = []
        for i, item in enumerate(self.advice, 1):
            lines.append(f"{i}. [{item['when']}] {item['do']}（自检：{item['verify']}）")
        if self.question:
            lines.append(self.question)
        return "\n".join(lines)


class Writer(Protocol):
    """写手契约：吐 (段名, 文本片段) 流。

    token 级还是段级由实现决定——回放写手一次给一整段，真模型逐 token。
    编排器不关心这一点，它只按"段切换"这个信号来收尾与校验。
    """

    name: str

    def stream(self, ctx: dict) -> Iterator[tuple[str, str]]: ...


# 默认答案：即便没有夹具，也要满足"三段式 + 建议三要素"，否则就是自己破坏自己的规则
DEFAULT_ADVICE = [{
    "when": "本周内",
    "do": "把最近三个月让你明显消耗的三件事写下来，各写一句「我能改变的部分」",
    "verify": "写完能数出至少一条你自己能动手的",
}]


class ReplayWriter:
    """按主模块取夹具；没有夹具时给一个合格但通用的答复。

    M1/M2 都保留它：`api/deps.py` 在没有密钥时用它，测试也用它，
    这样"没有模型也能把对话流程跑完"是常态，而不是例外。
    """

    name = "replay"

    def __init__(self, fixtures: dict[str, Answer | dict] | None = None):
        self.fixtures = fixtures or {}
        self.calls: list[dict] = []

    def compose(self, ctx: dict) -> Answer:
        self.calls.append(ctx)
        key = ctx.get("kind") or "generic"
        raw = self.fixtures.get(key) or self.fixtures.get("generic")
        if raw is None:
            return Answer(
                verdict=f"未来 3 个月，{ctx.get('kind_label', key)}这条线上的主线是「先稳后动」。",
                reason="这一段是回放占位答复：对话骨架已经跑通，模型内容属于接入真模型之后。",
                advice=list(DEFAULT_ADVICE),
                question="",
            )
        if isinstance(raw, Answer):
            return raw
        return Answer(verdict=raw.get("verdict", ""), reason=raw.get("reason", ""),
                      advice=raw.get("advice") or list(DEFAULT_ADVICE),
                      question=raw.get("question", ""))

    def stream(self, ctx: dict) -> Iterator[tuple[str, str]]:
        answer = self.compose(ctx)
        for seg, text in (("verdict", answer.verdict), ("reason", answer.reason),
                          ("advice", answer.advice_text())):
            if text:
                yield seg, text

    # 回放用的锚点：这三条在白名单里，`check_anchors` 会真的去盘上找。
    # 写假锚点会让回放测试在"格式过了、事实错了"的路径上通过——那是最坏的假绿。
    REPLAY_ANCHORS = ("[八字.日主=乙木]", "[八字.格局=伤官格]", "[紫微.命宫.地支=戌]")

    def stream_cards(self, ctx: dict) -> Iterator[str]:
        """回放的卡：把夹具的结论/依据拆成 3 张格式合格的卡。

        这不是"假装有解读"——`ReplayWriter` 的定位一直是"骨架能跑完"，
        它连三段式的正文都是占位（`compose()` 里写明了）。但它必须**格式合格**，
        否则卡路径的解析、自检、事件流在离线状态下根本没有东西可测。
        """
        answer = self.compose(ctx)
        bullets = [line.strip().lstrip("-·• ").strip()
                   for line in (answer.reason or "").split("\n") if line.strip()]
        reasons = [b for b in bullets if b] or ["回放占位：模型内容属于接入真模型之后。"]
        titles = ["表达方式", "关系中的安全感", "工作节奏"]
        parts = ["<<<洞察>>>", answer.verdict or "回放占位的一句话洞察。", "", "<<<主题>>>"]
        for index, title in enumerate(titles):
            observation = reasons[index % len(reasons)]
            anchor = self.REPLAY_ANCHORS[index % len(self.REPLAY_ANCHORS)]
            parts += [
                f"## {title}",
                f"观察：{observation}",
                "场景：",
                "- 回放场景一：把这句话套在最近一周的某件小事上，看对不对得上",
                "- 回放场景二：换个生活面（工作或关系）再套一次",
                "张力：回放占位：好处与代价都要写，这里只占位。",
                "尝试：回放占位：下次遇到类似情形，可以先停十分钟再回应。",
                "反思：这句话在你这周哪件事上出现过？",
                f"依据：{anchor}",
                "",
            ]
        parts += ["<<<边界>>>", "- 回放占位：出生时间精度与宫位可靠性以引擎给出为准。"]
        yield "\n".join(parts)

    def answer(self, ctx: dict) -> str:
        """追问不走回放：夹具是给首轮解读写的，拿来当追问会答非所问。

        "没有模型"要**说出来**（docs/37 的口径：脚本不可用就明说无法正式排盘），
        而不是把夹具里的一段建议当成对这个问题的回答——那是编造。
        """
        raise EngineUnavailableError(
            "llm",
            "追问要真实模型：现在没有配置 API key（或已设 LLM_DISABLED=1），"
            "首轮能回放，追问不编造",
            code="llm_unavailable", retryable=False,
            hint="在 ~/.dsh/.credentials.yaml 配 AIPING_API_KEY 后重启服务，追问就能用")


class ScriptedEngines:
    """假引擎：返回结构化假数据，并记录调用次数。"""

    def __init__(self, fail: dict[str, Exception] | None = None):
        self.calls: dict[str, int] = {}
        self.liunian_calls = 0
        self.fail = fail or {}

    def build(self, kind: str, slots, options: dict | None = None) -> dict:
        # `options` 只为与 RealEngines 同签名（假引擎不认任何可选图层）。
        # 两处签名一旦分叉，接口层改开关时就会在"回放/真算"之间走岔。
        self.calls[kind] = self.calls.get(kind, 0) + 1
        if kind in self.fail:
            raise self.fail[kind]
        if kind == "bazi":
            return {"pillars": {k: {"ganzhi": "甲子"} for k in ("year", "month", "day", "time")},
                    "day_master_strength": {"verdict": "身弱"},
                    "pattern": {"candidates": [{"pattern": "正官格"}]}}
        if kind == "ziwei":
            return {"core": {"soul_branch": "戌", "soul_palace_ganzhi": "丙戌",
                             "five_elements": "土五局"},
                    "palaces": [{"branch": "戌", "name": "命宫",
                                 "major_stars": [{"name": "天机"}, {"name": "天梁"}]}]}
        if kind == "astro":
            return {"angles": {"上升": {"sign": "天秤", "deg_in_sign": 1.25},
                               "天顶": {"sign": "巨蟹", "deg_in_sign": 1.43}},
                    "planets": [{"name": "太阳", "sign": "金牛", "house": 9}]}
        if kind == "tarot":
            return {"draw": {"seed": 12345, "time_factor": "morning", "spread": "three",
                             "cards": [{"name": "星星", "reversed": False}]}}
        raise AssertionError(f"未预期的模块：{kind}")

    def build_with_scope(self, kind: str, slots, *, scope, options: dict | None = None):
        return self.build(kind, slots, options=options), None

    def draw(self, question: str, spread: str) -> dict:
        self.calls["tarot"] = self.calls.get("tarot", 0) + 1
        if "tarot" in self.fail:
            raise self.fail["tarot"]
        return {"draw": {"seed": 12345, "time_factor": "morning", "spread": spread,
                         "cards": [{"name": "星星", "reversed": False}]}}

    def liunian(self, chart: dict, year: int) -> dict:
        self.liunian_calls += 1
        return {"target": {"year": year, "year_ganzhi": "丙午"}, "age": {"nominal": 37}}


class RealEngines:
    """生产适配器：直接调现有确定性引擎（不在这里做任何解读）。"""

    def __init__(self, today=None):
        import datetime as _dt
        self.today = today or _dt.date.today()

    # ---------------------------------------------------------------- 组输入
    @staticmethod
    def payload(slots) -> dict:
        from engine.orchestrator.slots import city_coords

        year, month, day = (int(x) for x in slots.birth_date.split("-"))
        body: dict[str, Any] = {
            "calendar_type": slots.calendar_type,
            "is_leap_month": slots.is_leap_month,
            "birth": {"year": year, "month": month, "day": day,
                      "hour": slots.hour, "minute": slots.minute},
            "gender": slots.gender,
            "time_precision": slots.time_precision,
        }
        # 出生地要一起传：八字要靠经度算真太阳时（有经度就自动开），
        # 少了它前端来的请求就永远是"未校正"，两边结果对不上。
        place = city_coords(slots.birthplace)
        if place is not None:
            body["birthplace"] = place
        return body

    def build(self, kind: str, slots, options: dict | None = None) -> dict:
        from engine.bazi.engine import build_bazi_chart
        from engine.ziwei.engine import build_ziwei_chart
        from engine.astro.engine import build_astro_chart
        from engine.orchestrator.slots import city_coords

        if kind == "bazi":
            return build_bazi_chart(self.payload(slots))
        if kind == "ziwei":
            payload = self.payload(slots)
            # 可选图层（宫干飞化）只能由调用方**显式**传 options 打开。
            # 不在这里塞默认值：这一层是飞星派读法，默认打开就是混派，
            # 而且会改变默认 payload（`tests/test_ziwei_alignment.py` 的金样本锁着）。
            if options:
                payload["options"] = dict(options)
            return build_ziwei_chart(payload)
        if kind == "astro":
            place = city_coords(slots.birthplace)
            if place is None:
                # 星盘必须要经纬度（engine/astro/engine.py：没有出生地就没有上升点与宫位），
                # 所以这里不能"少给一盘"糊过去，也不能抛裸 LookupError 让界面显示成
                # 「生成中断（LookupError），可以重试」——重试永远不可能成功，缺的是数据。
                from engine.common.errors import EngineUnavailableError, ChartInputError
                raise ChartInputError([{
                    "field": "birthplace",
                    "message": f"出生地「{slots.birthplace or '（未填）'}」查不到可用坐标（经纬度）",
                    "hint": "换一个城市名试试",
                }])
            body = self.payload(slots)
            return build_astro_chart({**body, "birthplace": place})
        raise AssertionError(f"不可直接构建：{kind}")

    def build_with_scope(self, kind: str, slots, *, scope, options: dict | None = None):
        if kind == "bazi" and scope is not None:
            from engine.bazi.engine import build_bazi_chart
            return build_bazi_chart(self.payload(slots), scope=scope)
        if kind == "ziwei" and scope is not None:
            from engine.ziwei.engine import build_ziwei_chart
            payload = self.payload(slots)
            if options:
                payload["options"] = dict(options)
            return build_ziwei_chart(payload, scope=scope)
        return self.build(kind, slots, options=options), None

    def draw(self, question: str, spread: str, seed: int | None = None,
             time_factor: str | None = None) -> dict:
        from engine.tarot.engine import build_tarot_draw
        payload: dict[str, Any] = {"spread": spread, "question": question}
        if seed is not None:
            payload["seed"] = seed
        if time_factor:
            payload["time_factor"] = time_factor
        return build_tarot_draw(payload)

    def liunian(self, chart: dict, year: int) -> dict:
        import datetime as _dt
        from engine.ziwei.liunian import build_ziwei_liunian
        return build_ziwei_liunian(chart, _dt.date(year, 7, 1))
