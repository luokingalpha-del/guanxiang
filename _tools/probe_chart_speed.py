"""量一下排盘本身多慢——决定 4.2「盘面复用」到底省的是什么。"""

import sys
import time

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.orchestrator.slots import Slots  # noqa: E402

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京", calendar_type="solar")


def main() -> int:
    from api.deps import get_engines

    engines = get_engines()
    rounds = 5
    totals = {}
    for kind in ("bazi", "ziwei", "astro"):
        first = time.perf_counter()
        engines.build(kind, SLOTS)
        first_cost = (time.perf_counter() - first) * 1000

        best = float("inf")
        for _ in range(rounds):
            t0 = time.perf_counter()
            engines.build(kind, SLOTS)
            best = min(best, (time.perf_counter() - t0) * 1000)
        totals[kind] = (first_cost, best)
        print(f"{kind:6s} 首次 {first_cost:7.1f} ms   热态最快 {best:7.1f} ms")

    all_three = sum(v[0] for v in totals.values())
    print(f"\n三盘合计（首次，含导入/缓存冷启动）：{all_three:.1f} ms")
    print(f"三盘合计（热态最快）：{sum(v[1] for v in totals.values()):.1f} ms")

    # 对照：一次真实解读里模型占多少
    print("\n对照——回放写手整条流的时间：")
    from api.deps import make_writer
    from engine.orchestrator.oneshot import ReadingRequest, reading

    req = ReadingRequest(mode="chart", slots={"birth_date": "1990-05-20", "hour": 14,
                                             "minute": 30, "time_precision": "L0",
                                             "gender": "male", "birthplace": "北京",
                                             "calendar_type": "solar"}, focus="overall")
    t0 = time.perf_counter()
    for _ in reading(req, writer=make_writer(), engines=engines):
        pass
    print(f"  回放写手：{(time.perf_counter() - t0) * 1000:.0f} ms（不含真实模型延迟）")
    return 0


if __name__ == "__main__":
    sys.exit(main())