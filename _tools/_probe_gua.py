import sys, json
sys.path.insert(0, '.')
from engine.gua import record as r

for payload in (
    dict(method="时间卦", when="2026-11-30 15:22", place="北京"),
    dict(method="数字卦", when="2026-11-30 15:22", place="北京", numbers=[8, 8]),
    dict(method="摇卦", when="2026-11-30 15:22", place="北京", throws=[7, 8, 9, 6, 7, 8]),
):
    d = r.build(r.GuaRequest(**payload)).to_dict()
    c = d["cast"]
    print("---", payload["method"], "---")
    print("农历:", d["lunar"]["date_label"], "| 时支:", d["lunar"]["hour_branch"], "(" + d["lunar"]["hour_from"] + ")")
    print("真太阳时校正:", d["true_solar"].get("total_correction_minutes"), "→", d["true_solar"].get("corrected"))
    print("本卦:", c["primary_text"], "动爻:", c["moving_labels"])
    print("互:", (c["mutual"] or {}).get("full"), "变:", (c["changed"] or {}).get("full"))
    bu = c["body_use"]
    print("体用:", bu["body"]["name"], "/", bu["use"]["name"], "→", bu["relation"]["kind"], bu["relation"]["leaning"])
    print("不确定:", json.dumps(d["uncertain"], ensure_ascii=False))
    print("提醒:", json.dumps(d["warnings"], ensure_ascii=False))