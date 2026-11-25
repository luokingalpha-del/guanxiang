import io
import json

d = json.load(io.open(r"D:\DeepSeek\紫薇斗数\engine\data\cities.json", encoding="utf-8"))
print("meta:", d["source"]["dataset"], "|", d["source"]["license"], "|", d["source"]["generated"])
cs = d["cities"]
print("条数 =", len(cs))
for target in ("Beijing", "Jingdezhen", "Luoyang", "Dongguan", "Sanya"):
    for c in cs:
        if c["name"] == target:
            print(f"  {target:11} id={c['id']:<9} {c['lat']},{c['lon']}  pop={c['pop']:>9}  zones={c['aliases'][:4]}")
            break
    else:
        print(f"  {target:11} ❌ 不在表内")