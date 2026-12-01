"""能力地图端点：把 `engine/capability.py` 的账本原样交给前端。

为什么由后端给而不是前端写死（同 `questions.py` 的理由）：
能力矩阵是**代码数据**，跟着实现走；在 TSX 里复制一份就会与真实状态分叉，
而这张图的产品价值恰恰是"说的和做的一致"——分叉了它就变成营销页。

响应里带上 `problems()` 的结果：如果账本自己不自洽，前端应当能显示出来
（而不是让一个谎报的格子悄悄上线）。
"""

from __future__ import annotations

from fastapi import APIRouter

from engine import capability as cap

router = APIRouter(tags=["capability"])

# 体系的显示顺序：与首页的两层入口同序（先"看这个人"的三个盘，再问事、再合盘）
SYSTEM_LABEL = {
    "bazi": "八字 · 子平法",
    "ziwei": "紫微斗数 · 三合派",
    "astro": "西方本命盘 · 回归黄道 Placidus",
    "tarot": "塔罗 · 韦特体系",
    "gua": "梅花易数",
    "synastry": "合盘",
    "knowledge": "知识条目",
    "cross": "跨体系融合",
}

STATE_LABEL = {
    "implemented": "已实现",
    "computable": "可算 · 无可核来源",
    "out_of_scope": "明确不做",
    "deprecated": "已下线",
}


@router.get("/capability")
def get_capability() -> dict:
    """整份能力矩阵：按体系分组，附状态计数与自检结果。

    `note` 里的"已知缺口/派别"是给行家看的，前端折叠显示即可，不要删——
    删了这页就只剩覆盖率，而没有"为什么"。
    """
    groups = []
    for system, items in cap.by_system().items():
        groups.append({
            "system": system,
            "label": SYSTEM_LABEL.get(system, system),
            "items": [{**item.to_dict(),
                       "state_label": STATE_LABEL.get(item.state, item.state)}
                      for item in items],
        })
    return {"groups": groups,
            "counts": cap.counts(),
            "states": [{"value": state, "label": STATE_LABEL[state]} for state in cap.STATES],
            "summary": cap.summary(),
            "problems": cap.problems()}
