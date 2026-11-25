"""核对两处编号口径是否自相矛盾（愚者 0 还是 1）。"""

import sys

sys.path.insert(0, ".")

from engine.tarot.analysis import MAJOR_NUMBER
from engine.tarot.meanings import describe

print(f"{'牌':6s} {'analysis.MAJOR_NUMBER':>22s} {'meanings.describe.number':>26s}")
mismatch = []
for name, num in MAJOR_NUMBER.items():
    shown = describe(name, "正位")["number"]
    flag = "" if num == shown else "  ← 不一致"
    if num != shown:
        mismatch.append(name)
    print(f"{name:6s} {num:>22d} {shown:>26d}{flag}")

print(f"\n不一致的牌：{len(mismatch)}/{len(MAJOR_NUMBER)}")
print("对位牌判定按 0 基：愚者(0)+世界(21)=21，所以「对位」成立；"
      "但 meanings 给世界的 number 是 22，模型若照抄就会写成「第 22 号」。")
print("\n宫廷牌：")
for rank in ("侍从", "骑士", "皇后", "国王"):
    print(f"  权杖{rank} → number = {describe(f'权杖{rank}', '正位')['number']}")