"""把 Prompt 里**承诺给模型**的锚点别名逐个打到真盘上。

为什么要单独做这一步：提示词里写着一列别名，模型照着写；
如果其中某个别名在真盘上解析不到，等于提示词在骗模型——
它写对了却被判"编造"，然后整段被重写、整篇被降级。
这种错误只在真实链路上暴露，单测里（用干净样板）永远看不见。
"""

import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.reading.verify import check_anchors
from engine.ziwei.engine import build_ziwei_chart

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                   "tz_offset_minutes": 480},
}

CHARTS = {
    "bazi": build_bazi_chart(dict(PAYLOAD)),
    "ziwei": build_ziwei_chart(dict(PAYLOAD)),
    "astro": build_astro_chart(dict(PAYLOAD)),
}

# 与 engine/reading/prompts/*.md 里「依据锚点」表格逐条对应
CANDIDATES = {
    "bazi": [
        "八字.日主.天干=乙", "八字.日主.五行=木", "八字.日主.强弱=身弱",
        "八字.日主.评分=-4.1", "八字.年柱.干支=庚午", "八字.月柱.干支=辛巳",
        "八字.日柱.干支=乙酉", "八字.时柱.干支=癸未", "八字.月令.地支=巳",
        "八字.月令.藏干=丙,庚,戊", "八字.格局.选定=伤官格", "八字.喜用.喜=水,木",
        "八字.喜用.忌=金,土,火", "八字.五行.权重=金", "八字.大运.方向=顺行",
        "八字.大运.起运=1995-12-10", "八字.流年.干支=丙午",
        "八字.胎元=壬申", "八字.命宫=辛巳", "八字.身宫=己丑",
    ],
    "ziwei": [
        "紫微.宫.命宫.主星=天机,天梁", "紫微.命宫.地支=戌", "紫微.五行局=土五局",
        "紫微.身宫.地支=子", "紫微.命主=禄存", "紫微.身主=火星",
        "紫微.四化.禄=太阳", "紫微.四化.忌=天同",
    ],
    "astro": [
        "占星.上升.星座=天秤", "占星.天顶.星座=巨蟹",
        "占星.行星.太阳.星座=金牛", "占星.行星.太阳.宫位=9",
        "占星.行星.月亮.星座=双鱼", "占星.相位.合相=0",
    ],
}


def main() -> int:
    failures = 0
    for kind, anchors in CANDIDATES.items():
        chart = CHARTS[kind]
        print(f"==== {kind} ====")
        for anchor in anchors:
            bad = check_anchors(f"[{anchor}]", chart)
            if bad:
                failures += 1
                print(f"  FAIL {anchor:34s} {bad[0].get('reason')} {str(bad[0].get('detail'))[:40]}")
    print(f"\n失败 {failures} 条 / 共 {sum(len(v) for v in CANDIDATES.values())} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
