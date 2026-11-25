"""验证错误契约在真实服务上的样子：五个键、能照着做、不泄漏实现。"""

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
KEYS = {"code", "field", "retryable", "message", "hint"}
LEAKS = ("Traceback", "LookupError", "ChartInputError", "EngineUnavailableError")


def call(path, payload=None, method=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def report(name, status, body, expect_code):
    ok = True
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        print(f"❌ {name}: 不是 JSON → {body[:80]}")
        return False
    missing = KEYS - set(parsed)
    if missing:
        ok = False
    if parsed.get("code") != expect_code:
        ok = False
    leaked = [w for w in LEAKS if w in body]
    if leaked:
        ok = False
    mark = "✅" if ok else "❌"
    print(f"{mark} {name}: HTTP {status} code={parsed.get('code')} "
          f"field={parsed.get('field')} retryable={parsed.get('retryable')}")
    print(f"      message: {parsed.get('message')}")
    print(f"      hint   : {parsed.get('hint')}")
    if missing:
        print(f"      ⚠️ 缺键：{sorted(missing)}")
    if leaked:
        print(f"      ⚠️ 泄漏：{leaked}")
    return ok


def main():
    slots = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
             "time_precision": "L0", "gender": "male", "calendar_type": "solar"}
    ok = True
    status, body = call("/api/reading", {"mode": "chart",
                                         "slots": {**slots, "birthplace": "火星城"}})
    ok &= report("未知出生地 /api/reading", status, body, "place_unknown")

    status, body = call("/api/chart", {"slots": {**slots, "birthplace": "火星城"},
                                       "kinds": ["astro"]})
    ok &= report("未知出生地 /api/chart", status, body, "place_unknown")

    status, body = call("/api/session/does-not-exist")
    ok &= report("会话不存在", status, body, "not_found")

    status, body = call("/api/reading", {"mode": "chart", "slots": {}})
    ok &= report("缺必填项", status, body, "invalid_input")

    # 正常路径没有退化
    status, body = call("/api/reading", {"mode": "chart",
                                         "slots": {**slots, "birthplace": "景德镇"}})
    good = status == 200 and "event: chart" in body and "event: error" not in body
    ok &= good
    print(f"{'✅' if good else '❌'} 正常路径：景德镇 HTTP {status}，"
          f"盘面事件={'有' if 'event: chart' in body else '无'}")
    print("\n结果：" + ("契约成立" if ok else "存在不符合项"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())