import json, sys
from datetime import date
from lunar_python import Solar

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

def jdn(d: date) -> int:
    # 公历 -> 儒略日数（noon-based, Fliegel-Van Flandern）
    a = (14 - d.month) // 12
    y = d.year + 4800 - a
    m = d.month + 12 * a - 3
    return d.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045

rows = []
for (y, m, d) in [(1900, 1, 1), (1949, 10, 1), (1984, 2, 2), (1990, 5, 20),
                  (2000, 1, 1), (2024, 1, 1), (2026, 11, 23), (2035, 7, 15)]:
    lu = Solar.fromYmd(y, m, d).getLunar()
    gz = lu.getDayInGanZhi()
    gi = STEMS.index(gz[0]); bi = BRANCHES.index(gz[1])
    # 索引 i: i%10==gi 且 i%12==bi
    idx = next(i for i in range(60) if i % 10 == gi and i % 12 == bi)
    rows.append({"date": f"{y}-{m:02d}-{d:02d}", "gz": gz, "cycle_index": idx,
                 "jdn": jdn(date(y, m, d)), "k": (idx - jdn(date(y, m, d))) % 60})

ks = {r["k"] for r in rows}
out = {"rows": rows, "distinct_k": sorted(ks)}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("OK", sorted(ks))
