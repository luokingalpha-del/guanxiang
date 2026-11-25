"""摸清塔罗模块的真实缺口：牌义覆盖率、缺席花色、位置语义、问题是否必填。

不是猜，是把可疑点跑出来看：
1. 16 张宫廷牌 + 4 张 Ace 在关键词表里到底有没有；
2. 三张大阿卡纳时 `absent_suits` 会怎么说（会不会说出"四个花色全部缺席"这种废话）；
3. 抽到的牌是否带位置语义（过去/现在/未来 之外，马蹄与凯尔特十字的七/十位靠模型猜）；
4. 服务端是否强制 question（产品是"选择+推荐"，不该被问答式绑住）。
"""

import sys

sys.path.insert(0, ".")

from engine.tarot import meanings
from engine.tarot.analysis import analyze
from engine.tarot.engine import build_tarot_draw

print("=== 1. 牌义覆盖 ===")
cov = meanings.coverage()
print(cov)

print("\n=== 2. 缺席花色的边界：三张大阿卡纳 ===")


def _fake(cards):
    return {"cards": cards}


majors_only = _fake([
    {"position": "过去", "card": "愚者", "orientation": "正位", "is_major": True},
    {"position": "现在", "card": "命运之轮", "orientation": "正位", "is_major": True},
    {"position": "未来", "card": "世界", "orientation": "逆位", "is_major": True},
])
a = analyze(majors_only)
print("major_ratio:", a["major_ratio"], "→", a["major_verdict"]["text"])
print("suit_count:", a["suit_count"])
print("absent_suits:", a["absent_suits"])
print("absent_note:", a["absent_note"])

print("\n=== 3. 位置语义：凯尔特十字的 10 个位置 ===")
out = build_tarot_draw({"spread": "celtic", "question": "要不要换工作", "seed": 12345,
                        "time_factor": "afternoon"})
for c in out["draw"]["cards"]:
    print(f"  {c['position']:6s} -> {c['card']}{c['orientation']}  键：{sorted(c.keys())}")

print("\n=== 4. question 是否必填（服务端） ===")
try:
    out2 = build_tarot_draw({"spread": "single", "seed": 999, "time_factor": "night"})
    print("不传 question 也能出牌：", out2["draw"]["cards"][0])
    print("reproduce.question =", repr(out2["reproduce"]["question"]))
except Exception as exc:
    print("失败：", type(exc).__name__, exc)

print("\n=== 5. meanings.describe 的返回形状 ===")
print(meanings.describe("权杖侍从", "逆位"))