import json, sys
from lunar_python import Solar

out = {}
for sect in (1, 2):
    rows = []
    for (y, m, d, h, mi) in [
        (1990, 5, 20, 22, 30),
        (1990, 5, 20, 23, 0),
        (1990, 5, 20, 23, 30),
        (1990, 5, 21, 0, 0),
        (1990, 5, 21, 0, 30),
        (1990, 5, 21, 1, 0),
    ]:
        s = Solar.fromYmdHms(y, m, d, h, mi, 0)
        lu = s.getLunar()
        ec = lu.getEightChar()
        ec.setSect(sect)
        rows.append({
            "input": f"{y}-{m:02d}-{d:02d} {h:02d}:{mi:02d}",
            "lunar": lu.toString(),
            "day_gz": ec.getDay(),
            "time_gz": ec.getTime(),
            "time_zhi": ec.getTimeZhi(),
        })
    out[f"sect={sect}"] = rows

# 大运方向：阳年男/阳年女/阴年男/阴年女
dirs = []
for (label, y, m, d, h, gender) in [
    ("阳年(庚)男", 1990, 5, 20, 14, 1),
    ("阳年(庚)女", 1990, 5, 20, 14, 0),
    ("阴年(辛)男", 1991, 5, 20, 14, 1),
    ("阴年(辛)女", 1991, 5, 20, 14, 0),
]:
    ec = Solar.fromYmdHms(y, m, d, h, 0, 0).getLunar().getEightChar()
    yun = ec.getYun(gender)
    da = yun.getDaYun()
    dirs.append({
        "case": label, "year_gz": ec.getYear(), "forward": yun.isForward(),
        "start": f"{yun.getStartYear()}y{yun.getStartMonth()}m{yun.getStartDay()}d{yun.getStartHour()}h",
        "first_real_dayun": da[1].getGanZhi(), "first_start_age": da[1].getStartAge(),
    })
out["dayun_direction"] = dirs

# 闰月案例：2020 闰四月
leap = []
for (y, m, d) in [(2020, 5, 23), (2020, 6, 21), (2020, 6, 22)]:
    lu = Solar.fromYmd(y, m, d).getLunar()
    leap.append({"solar": f"{y}-{m:02d}-{d:02d}", "lunar": lu.toString(),
                 "month_raw": lu.getMonth(), "is_leap": lu.getMonth() < 0})
out["leap_probe"] = leap

with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("OK")
