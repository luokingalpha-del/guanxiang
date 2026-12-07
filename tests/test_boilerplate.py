# -*- coding: utf-8 -*-
"""套话检测的样板与反证（P5-95）。

用户实测原话：「套话太多了，也没有看出专业性」。这一组测试钉两件事：
1. 那段输出的典型句子必须被数出来（否则模块等于没开）；
2. 具体到行为的句子必须**不**被误伤（否则写手会被逼成另一种空话）。
"""
from __future__ import annotations

from engine.reading import boilerplate


class TestHits:
    def test_the_users_sample_is_caught(self):
        text = ("乙木本性柔和、适应力强；庚金正官合身，重责任、守规矩、爱面子。"
                "正官合身，适合稳定平台、组织体系、管理岗位或专业技术路线。"
                "更适合团队合作、稳扎稳打。")
        found = boilerplate.hits(text)
        assert "适应力强" in found
        assert "重责任" in found
        assert "适合稳定平台" in found
        assert "稳扎稳打" in found
        assert len(found) >= 4

    def test_concrete_behaviour_is_not_flagged(self):
        text = ("对方隔了很久才回，你嘴上说没事，心里已经记了一笔。"
                "你会在心里给对方打分，分数够了才敢放松。"
                "下次被问到意见，先说一句「我想一下」。")
        assert boilerplate.hits(text) == []

    def test_threshold_needs_three(self):
        two = "性格温和，责任心强。"
        three = "性格温和，责任心强，为人踏实。"
        assert boilerplate.measure(two)["over_threshold"] is False
        assert boilerplate.measure(three)["over_threshold"] is True

    def test_empty_text(self):
        assert boilerplate.measure("")["boilerplate_hits"] == 0
