"""出站数据审计：发往第三方模型的每一条消息，逐字段核。

跑法：
    python _tools/audit_outbound.py

它回答三个问题：
1. 哪些**原始输入**已经不外发了（地名、性别、钟表时间、公历生日、经纬度）；
2. 还剩下哪些"看起来像身份信息"的串，以及每一个为什么留下（盘面依据 / 规则文案）；
3. 裁剪有没有把解读必需的东西一起削掉。

限度写在 `docs/17-出站数据清单.md`：四柱与农历三要素 + 时支本身就是生辰的等价写法，
所以这不是匿名化，只是不发与解读无关的身份字段。
"""

from __future__ import annotations

import json
import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from api.deps import get_engines
from engine.orchestrator.slots import Slots
from engine.reading.prompt_builder import build_messages, prompt_view
from engine.tarot.engine import build_tarot_draw
from engine.ziwei.liunian import attach_liunian

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京", calendar_type="solar")

# 必须消失的原始输入
FORBIDDEN = {
    "出生地名": "北京",
    "性别": "male",
    "钟表时间": "14:30",
    "校正后时间": "14:19",
    "公历生日": "1990-05-20",
    "经度": "116.41",
    "纬度": "39.9",
}

# 留下是合理的，但必须写清理由。
# 只列多字的串：单字（"男"、"未"）在中文里到处都是，不等于字段泄露。
ACCEPTED = {
    "1990": "农历年份：紫微按农历排盘，去掉就排不出宫",
    "庚午": "年干支：盘面依据",
    "阳男阴女": "规则文案（大限顺逆的判定规则），不是用户性别",
}


def main() -> int:
    engines = get_engines()
    charts = {
        "bazi": engines.build("bazi", SLOTS),
        # 紫微必须走**生产同一条路**：`engine.build` 只出本命盘，
        # 真正发出去的那份是 oneshot 里 `attach_liunian` 挂过流年（含流曜、十二神）的。
        # 少了这一步，本文的"出站字符数"会少报 6k+ 字符，等于审计的不是真东西。
        "ziwei": attach_liunian(engines.build("ziwei", SLOTS)),
        "astro": engines.build("astro", SLOTS),
        "tarot": build_tarot_draw({"spread": "three", "question": "要不要换工作",
                                   "seed": 424242, "time_factor": "afternoon"}),
    }

    problems: list[str] = []
    for kind, chart in charts.items():
        messages = build_messages(kind, chart)
        text = "\n".join(m.content for m in messages)
        view = prompt_view(kind, chart)
        print("=" * 78)
        print(f"{kind}: 消息 {len(text)} 字符 / prompt_view 顶层键 {len(view)}")
        print(f"  键：{list(view)}")

        hits = {name: s for name, s in FORBIDDEN.items() if s in text}
        if hits:
            for name, s in hits.items():
                idx = text.find(s)
                problems.append(f"{kind} 仍外发{name}「{s}」")
                print(f"  ✗ {name}「{s}」→ …{text[max(0, idx - 50):idx + 50]}…")
        else:
            print("  ✓ 原始输入（地名/性别/钟表时间/公历生日/经纬度）一律未外发")

        left = {s: why for s, why in ACCEPTED.items() if s in text}
        for s, why in left.items():
            print(f"  · 留下「{s}」：{why}")

        # 裁剪不能把盘面一起削掉
        must = {"bazi": ("pillars", "wuxing_balance", "dayun"),
                "ziwei": ("palaces", "core", "sihua"),
                "astro": ("angles", "houses", "planets", "aspects"),
                "tarot": ("draw", "positions", "analysis", "meanings")}[kind]
        missing = [k for k in must if not view.get(k)]
        if missing:
            problems.append(f"{kind} 裁剪过度，缺 {missing}")
            print(f"  ✗ 裁剪过度，缺 {missing}")
        else:
            print(f"  ✓ 盘面要素齐全：{list(must)}")

        # 真太阳时：结构化事实在，绝对时刻不在
        if kind in ("bazi", "ziwei"):
            facts = view.get("true_solar_time") or {}
            prose = [w for w in chart["warnings"] if w.startswith("真太阳时已校正")]
            ok = (facts.get("applied") is True
                  and "钟表时间" not in json.dumps(facts, ensure_ascii=False)
                  and prose and "14:30" in prose[0])
            print(f"  {'✓' if ok else '✗'} 真太阳时：模型拿结构化事实，绝对时刻只留在"
                  f"{'用户可见告警' if prose else '（无校正）'}")
            if not ok:
                problems.append(f"{kind} 的真太阳时处理不对")

    print("=" * 78)
    if problems:
        print(f"判定：失败（{len(problems)} 项）")
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print("判定：通过（原始输入不外发；盘面完整；真太阳时改为结构化事实）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
