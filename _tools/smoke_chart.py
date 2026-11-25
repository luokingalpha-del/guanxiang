import json, urllib.request
body = json.dumps({
    "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
              "gender": "male", "birthplace": "北京"},
    "kinds": ["bazi"],
}, ensure_ascii=False).encode("utf-8")
req = urllib.request.Request("http://127.0.0.1:8000/api/chart", data=body,
                             headers={"Content-Type": "application/json"})
res = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
chart = res[0]["chart"]
print("true_solar_time:", chart["ruleset"]["true_solar_time"], "/ source:", chart["ruleset"]["true_solar_time_source"])
print("solar_time:", chart["solar_time"]["corrected_datetime"], "total:", chart["solar_time"]["total_correction_minutes"])
print("pillars:", " ".join(chart["pillars"][k]["ganzhi"] for k in ("year","month","day","time")))
print("summary:", res[0]["summary"])
print("warning:", next((w for w in chart["warnings"] if "真太阳时" in w), "(无)"))
