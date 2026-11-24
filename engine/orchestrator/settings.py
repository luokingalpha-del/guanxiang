"""输出档位：决定 max_tokens、重写预算与温度。

分档是**延迟与合规率的权衡**，不是话术区别（docs/10 §6.4）：

| 档位 | max_tokens | 重写 | 用在什么场景 |
|---|---|---|---|
| quick | 2000 | 0（不过校验就删句/标黄） | 简单追问、一句话结论 |
| standard | 6000 | 1（只重写失败的那段） | 默认 |
| deep | 8000 | 2 | 用户明确要"详细说说" |

**预算里必须留出思考的空间**（2026-11 实测）：现在的模型（如 `deepseek-flash`）
会先吐 `reasoning_content` 再吐正文，思考过程照样计入 `max_tokens`。
拿一份 10992 字的八字 prompt 实测：思考 2811 字、正文 842 字就撞到 2600 上限
（`finish_reason=length`）。按旧档位（500/900/2000）跑，思考和正文的比例会更离谱——
900 token 差不多刚够想完，报告正文还没开始就结束了。
所以这里不是"调大一点更好看"，而是**旧数字对推理模型根本不成立**。

后续更狠的一次实测（同一份 prompt，4500 token）：思考 9916 字、正文 **0 字**，
`finish_reason=length`。也就是说思考量本身有波动，撞上限时正文可能一个字都不剩。
所以除了抬高预算，`build_reading` 还必须把"正文为空"当成一种独立的失败来重试——
只看 `length` 不够，因为"截断"和"空"对读者的影响完全不同。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Mode:
    name: str
    max_tokens: int
    rewrites: int
    temperature: float


MODES: dict[str, Mode] = {
    "quick": Mode("quick", 2000, 0, 0.4),
        # rewrites 从 1 提到 2：实测三轮产品链路里有 1 轮，结论段第一次重写后仍无锚点，
    # 一整份解读就被降级成裸盘面。段落级重写的代价很小（几百 token），
    # 与其为一次没写好的结论丢掉整篇，不如再给它一次机会。
    "standard": Mode("standard", 6000, 2, 0.6),
    "deep": Mode("deep", 8000, 2, 0.6),
}
DEFAULT_TIER = "standard"

DEEP_WORDS = ("详细", "展开", "具体说说", "深入", "完整", "报告")
QUICK_MAX_CHARS = 10


def pick_tier(text: str, *, action: str = "", mode: str = "pro") -> Mode:
    """档位选择规则写在这里，别散落在调用点。"""
    text = text or ""
    if any(w in text for w in DEEP_WORDS):
        return MODES["deep"]
    if action == "doubt":
        return MODES["quick"]
    if len(text) <= QUICK_MAX_CHARS and action in ("trend", "advice", ""):
        return MODES["quick"]
    return MODES[DEFAULT_TIER]
