import io
for p, lo, hi in ((r"tests\test_astro_reading.py", 128, 190),
                  (r"tests\test_ziwei_reading.py", 132, 165),
                  (r"tests\test_reading_pipeline.py", 1, 1)):
    t = io.open(p, encoding="utf-8").read().splitlines()
    print("=" * 20, p)
    for i in range(lo - 1, min(hi, len(t))):
        print(f"{i+1:4d}| {t[i]}")
