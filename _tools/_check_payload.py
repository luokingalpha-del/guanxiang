import json, urllib.request

body = {"mode": "chart", "focus": "overall", "tier": "quick",
        "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                  "time_precision": "L0", "gender": "male", "birthplace": "北京"}}
req = urllib.request.Request("http://127.0.0.1:8000/api/reading",
                             data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=300) as resp:
    for raw in resp:
        line = raw.decode("utf-8").rstrip("\n")
        if not line.startswith("data: "):
            continue
        try:
            payload = json.loads(line[6:])
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        kind = payload.get("kind") or payload.get("type")
        pk = payload.get("payload") or {}
        if isinstance(pk, dict) and "facts" in pk:
            print(kind, "->", list(pk.keys()), "| facts:", [f["k"] for f in pk["facts"]])
            if kind == "bazi":
                print("   pillars:", [p["gan"] + p["zhi"] for p in pk.get("pillars", [])],
                      "| elements:", pk.get("elements"))
            if kind == "ziwei":
                print("   sihua:", pk.get("sihua"))
        if payload.get("type") == "done":
            break