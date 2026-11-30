"""临时探针：看原文有没有接上、存疑标注有没有出来。"""
import json
import sys

sys.path.insert(0, ".")

from engine.gua import record as r  # noqa: E402

first = r.build(r.GuaRequest(method="数字卦", when="2026-11-30 15:22", place="北京",
                             numbers=[8, 8, 1])).to_dict()
print("本卦:", first["cast"]["primary_text"], "动爻:", first["cast"]["moving_labels"])
print("卦辞:", first["texts"]["guaci"])
print("爻辞:", first["texts"]["yaoci"])
print("状态:", first["texts"]["status"])
print("来源:", first["texts"]["source"])
print("不确定:", json.dumps(first["uncertain"], ensure_ascii=False))

second = r.build(r.GuaRequest(method="数字卦", when="2026-11-30 15:22", place="北京",
                              numbers=[29, 29])).to_dict()
print("---", second["cast"]["primary_text"], "|", second["texts"]["guaci"])
print("状态:", second["texts"]["status"], "| 存疑:", second["texts"]["disputed"])
print("不确定末尾:", second["uncertain"][-2:])
