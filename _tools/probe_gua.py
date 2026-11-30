"""临时探针：三条起卦路径各跑一次，人工看一眼事实层对不对。

正式验证在 tests/test_gua.py 与 _tools/check_divination.py；这个脚本只用来盯输出。
"""
import json
import sys

sys.path.insert(0, ".")

from engine.gua import record as r  # noqa: E402

CASES = (
    dict(method="时间卦", when="2026-11-30 15:22", place="北京"),
    dict(method="数字卦", when="2026-11-30 15:22", place="北京", numbers=[8, 8]),
    dict(method="摇卦", when="2026-11-30 15:22", place="北京", throws=[7, 8, 9, 6, 7, 8]),
)

for payload in CASES:
    record = r.build(r.GuaRequest(**payload)).to_dict()
    cast = record["cast"]
    print("---", payload["method"], "---")
    print("农历:", record["lunar"]["date_label"],
          "| 时支:", record["lunar"]["hour_branch"],
          "(" + record["lunar"]["hour_from"] + ")")
    print("真太阳时:",
          record["true_solar"].get("total_correction_minutes"), "→",
          record["true_solar"].get("corrected"))
    print("本卦:", cast["primary_text"], "动爻:", cast["moving_labels"])
    print("互:", (cast["mutual"] or {}).get("full"), "变:", (cast["changed"] or {}).get("full"))
    body_use = cast["body_use"]
    print("体用:", body_use["body"]["name"], "/", body_use["use"]["name"], "→",
          body_use["relation"]["kind"], body_use["relation"]["leaning"])
    print("不确定:", json.dumps(record["uncertain"], ensure_ascii=False))
    print("提醒:", json.dumps(record["warnings"], ensure_ascii=False))
