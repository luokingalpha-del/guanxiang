# -*- coding: utf-8 -*-
"""P3 limited, source-approved claims with exact reviewed segments."""
from __future__ import annotations

LIMITED_CLAIMS = {
    "bz.ditian.shuaiwang": "旺中有衰者存，不可損也",
    "bz.tiande": "能回凶作善",
    "zw.tianfu.caibo": "天府富足",
    "zw.tianji.caibo": "天机劳心费力生财",
    "zw.tianxiang.guanlu": "官祿得之則顯榮",
    "zw.lianzhen.guanlu": "在官祿有威權",
    "zw.wuqu.caibo": "武曲丰足",
}

REVIEWED = {
    "bz.ditian.shuaiwang": {
        "rule_version": "adbf49c9f7d5ece0",
        "system": "bazi",
        "segment": {
            "book": "滴天髓",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "844360",
            "paragraph": "衰旺論·旺則宜洩宜傷",
            "quote_sha256": "644ff3a6e0322303825cf1e0bb34423222810fabdd9283b4a7ba7b4fda9b4d92",
        },
    },
    "bz.tiande": {
        "rule_version": "d1e3c58b6901d201",
        "system": "bazi",
        "segment": {
            "book": "三命通會",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "2184219",
            "paragraph": "卷三·论天月德（天德）",
            "quote_sha256": "1f0bb8ec077453d749037e3809994d992cad4c8da6b69eab0da46c096a98661b",
        },
    },
    "zw.tianfu.caibo": {
        "rule_version": "544d461daa5ca2cb",
        "system": "ziwei",
        "segment": {
            "book": "紫微斗數全書",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "1963110",
            "paragraph": "卷二·五财帛·天府",
            "quote_sha256": "d87d84c5c896fe956d939c9f897c0463421e1d128cc5c0ceb05e48266850b45d",
        },
    },
    "zw.tianji.caibo": {
        "rule_version": "9ee4a0edac5f4e75",
        "system": "ziwei",
        "segment": {
            "book": "紫微斗數全書",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "1963110",
            "paragraph": "卷二·五财帛·天机",
            "quote_sha256": "75e8668febc054924a7dfa85c057f64458f6e42a60a6703069a3c7f2808b3556",
        },
    },
    "zw.tianxiang.guanlu": {
        "rule_version": "60ba1f48850f5e18",
        "system": "ziwei",
        "segment": {
            "book": "紫微斗數全書",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "13706661",
            "paragraph": "卷一·問天相星所主若何？",
            "quote_sha256": "2e24db0b17a1dd439503076aaf29c825a561085a01b0c1cd267ae5d91ca545b7",
        },
    },
    "zw.lianzhen.guanlu": {
        "rule_version": "d025427e32ccc425",
        "system": "ziwei",
        "segment": {
            "book": "紫微斗數全書",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "13706661",
            "paragraph": "卷一·問廉貞所主若何？",
            "quote_sha256": "22715de0e61b7c5da29590680fb54958956a57990a1a6c37a070a16c8afdcdd2",
        },
    },
    "zw.wuqu.caibo": {
        "rule_version": "d0ddb3c8954c5a96",
        "system": "ziwei",
        "segment": {
            "book": "紫微斗數全書",
            "edition": "维基文库电子本，未与影印本对校",
            "revision": "1963110",
            "paragraph": "卷二·五财帛·武曲",
            "quote_sha256": "b8ec0a820ff0083b60f21e5aa37f78d3127a0cf0ef05c63be68e744238ef78be",
        },
    },
}


def limited_claim(rule_id: str) -> str | None:
    return LIMITED_CLAIMS.get(rule_id)
