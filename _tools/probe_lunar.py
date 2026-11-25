import json, sys, inspect
from lunar_python import Solar, Lunar

out = {}
s = Solar.fromYmdHms(1990, 5, 20, 14, 30, 0)
lunar = s.getLunar()
ec = lunar.getEightChar()

out["eightchar_public"] = [m for m in dir(ec) if not m.startswith("_")]
out["sample"] = {
    "solar": s.toYmdHms(),
    "lunar": lunar.toString(),
    "lunar_y": lunar.getYear(), "lunar_m": lunar.getMonth(), "lunar_d": lunar.getDay(),
    "is_leap": lunar.getMonth() < 0,
    "year_gz": ec.getYear(), "month_gz": ec.getMonth(), "day_gz": ec.getDay(), "time_gz": ec.getTime(),
    "year_gan": ec.getYearGan(), "year_zhi": ec.getYearZhi(),
    "month_gan": ec.getMonthGan(), "month_zhi": ec.getMonthZhi(),
    "day_gan": ec.getDayGan(), "day_zhi": ec.getDayZhi(),
    "time_gan": ec.getTimeGan(), "time_zhi": ec.getTimeZhi(),
    "shishen_gan": [ec.getYearShiShenGan(), ec.getMonthShiShenGan(), ec.getDayShiShenGan(), ec.getTimeShiShenGan()],
    "shishen_zhi": [ec.getYearShiShenZhi(), ec.getMonthShiShenZhi(), ec.getDayShiShenZhi(), ec.getTimeShiShenZhi()],
    "hide_gan": [ec.getYearHideGan(), ec.getMonthHideGan(), ec.getDayHideGan(), ec.getTimeHideGan()],
    "nayin": [ec.getYearNaYin(), ec.getMonthNaYin(), ec.getDayNaYin(), ec.getTimeNaYin()],
    "dishi": [ec.getYearDiShi(), ec.getMonthDiShi(), ec.getDayDiShi(), ec.getTimeDiShi()],
    "taiyuan": ec.getTaiYuan(),
    "minggong": ec.getMingGong(),
    "shengong": ec.getShenGong(),
    "wuxing": ec.getDayWuXing() if hasattr(ec, "getDayWuXing") else None,
}

yun = ec.getYun(1)
out["yun_public"] = [m for m in dir(yun) if not m.startswith("_")]
out["yun_sample"] = {
    "start_year": yun.getStartYear(), "start_month": yun.getStartMonth(),
    "start_day": yun.getStartDay(), "start_hour": yun.getStartHour(),
    "start_solar": yun.getStartSolar().toYmdHms(),
}
dy = yun.getDaYun()
out["dayun_count"] = len(dy)
out["dayun_sample"] = []
for i in range(min(3, len(dy))):
    d = dy[i]
    out["dayun_sample"].append({
        "idx": i, "start_age": d.getStartAge(), "end_age": d.getEndAge(),
        "start_year": d.getStartYear(), "end_year": d.getEndYear(), "ganzhi": d.getGanZhi(),
        "pub": [m for m in dir(d) if not m.startswith("_")] if i == 0 else None,
    })
if len(dy) > 1:
    ln = dy[1].getLiuNian()
    out["liunian_sample"] = [{"year": x.getYear(), "age": x.getAge(), "gz": x.getGanZhi()} for x in ln[:3]]

# 校验换年口径：立春前后
probe = {}
for (y, m, d, h) in [(1990, 2, 3, 12), (1990, 2, 5, 12), (1990, 1, 25, 12), (1990, 2, 4, 12)]:
    ss = Solar.fromYmdHms(y, m, d, h, 0, 0)
    ll = ss.getLunar()
    e2 = ll.getEightChar()
    probe[f"{y}-{m:02d}-{d:02d} {h:02d}:00"] = {
        "lunar": ll.toString(),
        "year_gz": e2.getYear(), "month_gz": e2.getMonth(), "day_gz": e2.getDay(),
        "year_gz_by_lichun": ll.getYearInGanZhiByLiChun() if hasattr(ll, "getYearInGanZhiByLiChun") else None,
        "year_gz_by_exact": ll.getYearInGanZhiExact() if hasattr(ll, "getYearInGanZhiExact") else None,
        "jieqi_prev": None,
    }
    try:
        prev = ll.getPrevJieQi(True)
        probe[f"{y}-{m:02d}-{d:02d} {h:02d}:00"]["jieqi_prev"] = [prev.getName(), prev.getSolar().toYmdHms()]
    except Exception as e:
        probe[f"{y}-{m:02d}-{d:02d} {h:02d}:00"]["jieqi_prev"] = f"ERR {e}"
out["lichun_probe"] = probe

with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("OK")
