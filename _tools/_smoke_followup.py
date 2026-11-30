import sys
sys.path.insert(0, ".")

from fastapi.testclient import TestClient

from api.main import create_app

with TestClient(create_app()) as c:
    r = c.post("/api/followup", json={"session_id": "nope-xxxx",
                                      "question": "今年哪几个月最要紧"})
    print("未知会话:", r.status_code, r.json().get("detail"))
    r2 = c.post("/api/followup", json={"session_id": "nope-xxxx", "question": "短"})
    print("问题太短:", r2.status_code)
