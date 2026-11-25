"""离线自检：验证 verify_real_key.py 的分析函数本身（不需要密钥）。

真 key 验证脚本最大的风险不是模型，而是**度量工具自己有 bug**——
比如亮度对照写错、锚点正则漏掉 `（辰）` 这种全角括号，就会在真跑时给出错误的结论。
所以这些函数用合成文本单独测一遍。
"""

import importlib.util
import json
import sys

sys.path.insert(0, ".")
sys.path.insert(0, "_tools")

spec = importlib.util.spec_from_file_location("vrk", "_tools/verify_real_key.py")
vrk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vrk)

charts = vrk.local_charts()
print("local_charts 键:", list(charts))
ziwei = charts["紫微"]
ming = next(p for p in ziwei["palaces"] if p["name"] == "命宫")
print("命宫:", ming["branch"],
      [(s["name"], s["brightness"]) for s in ming["major_stars"] + ming["minor_stars"]])
print("有流年:", bool(ziwei.get("liunian")))

TEXT = """## 结论
命宫天机在戌为利[紫微.宫.命宫.亮度.天机=利]，天梁庙[紫微.宫.命宫.亮度.天梁=庙]。
四正见午[紫微.宫.命宫.四正=戌寅午辰]，三方为寅午戌[紫微.宫.命宫.三方=寅午戌]。
对宫是迁移[紫微.宫.命宫.对宫=迁移（辰）]。
太阳在午为旺，太阴在子为庙；左辅落陷，天机落陷。另有太阴庙旺之说。
庚午年[八字.年柱=庚午]。

## 依据
同上。

## 建议
```
- 本周 写下三条 自检：情绪起伏
- 随便说说
```
"""

census = vrk.anchor_census(TEXT)
print("\n锚点普查:", json.dumps(census, ensure_ascii=False))
assert census["total"] == 6, census["total"]
assert census["by_system"] == {"紫微": 5, "八字": 1}, census["by_system"]
assert len(census["new_anchors"]) == 5, census["new_anchors"]
assert census["missing_value"] == [], census["missing_value"]

print("\n亮度核对:")
findings = vrk.brightness_compliance(TEXT, ziwei)
for f in findings:
    print("  ", json.dumps(f, ensure_ascii=False))

by_star = {(f["star"], f["claim"]): f["verdict"] for f in findings}
assert by_star[("天机", "利")] == "一致", by_star
assert by_star[("天梁", "庙")] == "一致", by_star
assert by_star[("天机", "落陷")] == "不一致", by_star        # 本盘天机在戌是利，不是陷
assert by_star[("左辅", "落陷")] == "本盘不评亮度", by_star   # 八颗辅星之一
# 点了宫位但本盘该星不落在那儿：这是"位置对不上"，不是"档位写错"——
# 两者给模型的反馈完全不同，混为一谈会让排查方向跑偏
sited = [f for f in findings if "claimed_position" in f]
assert [(f["star"], f["verdict"]) for f in sited] == [
    ("天机", "一致"), ("太阳", "该星不在所提宫位"), ("太阴", "该星不在所提宫位")], sited
# 不点宫位时按本盘落宫判：太阴在财帛为「不」，说它庙旺就是不一致
no_pos = [f for f in findings if f["star"] == "太阴" and "claimed_position" not in f]
assert no_pos and no_pos[0]["verdict"] == "不一致", no_pos

ADVICE = "```\n- 本周 写下三条 自检：情绪起伏\n- 随便说说\n```"
contract = vrk.advice_contract(ADVICE)
print("\n建议契约:", contract)
assert contract["items"] == 2 and contract["with_window"] == 1 and contract["with_check"] == 1

markers = vrk.report_markers(TEXT)
print("分段结构:", markers)
assert markers["complete"] is True, markers
assert markers["style"] == "标题", markers          # 合成文本用的是 `## ` 标题

assert vrk.report_markers("只有半句话，被截断了")["complete"] is False

print("\n离线自检全部通过")