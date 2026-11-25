import json, urllib.request

def post(path, body):
    req = urllib.request.Request("http://127.0.0.1:8000" + path,
                                data=json.dumps(body, ensure_ascii=False).encode(),
                                headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

slots = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
         "gender": "male", "birthplace": "乌鲁木齐"}
res = post("/api/chart", {"slots": slots, "kinds": ["bazi", "ziwei"]})
for item in res:
    chart = item["chart"]
    rs = chart["ruleset"]
    hour = chart["pillars"]["time"]["zhi"] if item["kind"] == "bazi" else chart["calendar"]["hour_branch"]
    print(f"{item['kind']:6s} 真太阳时={rs['true_solar_time']} 来源={rs['true_solar_time_source']} 时辰={hour}")
warn = [w for w in res[1]["chart"]["warnings"] if "真太阳时" in w]
print("紫微告警:", warn[0][:110] if warn else "(无)")
