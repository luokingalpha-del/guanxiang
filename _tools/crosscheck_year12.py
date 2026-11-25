"""将前/岁前十二神 × iztro 逐宫对账。"""
import json
import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.ziwei import extras

golden = json.loads(open(r"D:\DeepSeek\紫薇斗数\_tools\iztro-oracle\year12_golden.json",
                         encoding="utf-8").read())
ZHI = extras.ZHI

bad_jq, bad_sq, checks = [], [], 0
for case in golden:
    zhi = case["yearZhi"]
    jq = {ZHI[i]: name for i, name in extras.jiangqian12(zhi).items()}
    sq = {ZHI[i]: name for i, name in extras.suiqian12(zhi).items()}
    for palace in case["palaces"]:
        want_jq = palace["jiangqian12"]
        want_sq = palace["suiqian12"]
        got_jq = jq.get(palace["branch"])
        got_sq = sq.get(palace["branch"])
        checks += 1
        if got_jq != want_jq:
            bad_jq.append((case["date"], zhi, palace["branch"], want_jq, got_jq))
        if got_sq != want_sq:
            bad_sq.append((case["date"], zhi, palace["branch"], want_sq, got_sq))

print(f"对账宫位 {checks} 个")
print(f"将前十二神 不符 {len(bad_jq)}")
for row in bad_jq[:6]:
    print("  ", row)
print(f"岁前十二神 不符 {len(bad_sq)}")
for row in bad_sq[:6]:
    print("  ", row)

# 顺带把 12 个年支的完整排布打出来，便于人眼抽查
print("\n年支 → 将星位 / 岁建位")
for zhi in ZHI:
    jq = extras.jiangqian12(zhi)
    star = next(ZHI[i] for i, n in jq.items() if n == "将星")
    sq = extras.suiqian12(zhi)
    jian = next(ZHI[i] for i, n in sq.items() if n == "岁建")
    print(f"  {zhi}: 将星在{star} · 岁建在{jian}")