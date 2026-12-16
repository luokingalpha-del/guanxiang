# -*- coding: utf-8 -*-
"""P3 limited, source-approved claims; first single-rule entry only."""
from __future__ import annotations

LIMITED_CLAIMS = {
    "bz.ditian.shuaiwang": "旺中有衰者存，不可損也",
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
}


def limited_claim(rule_id: str) -> str | None:
    return LIMITED_CLAIMS.get(rule_id)
