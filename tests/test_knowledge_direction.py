# -*- coding: utf-8 -*-
"""同向性判定的验收：登记表、档位映射、K1/K7 的口径。

这一组测试要挡的四类事故：

1. **登记表过期**：引文改字/换版之后，旧判定还留着，看起来像"判过了"。
2. **判定没有证据**：anchor 不在引文里、anchor 只有一两个字。
3. **判了不等于用了**：登记表判了 `无对应`，档位与 K1 却照旧给分。
4. **弱支持当挡箭牌**：所有拿不准的都写 `弱支持`，却不写缺哪一环。

第 4 条只能机械地挡（要求 `why` 里出现「缺」字），这是刻意的：判得对不对没法测，
但"有没有按规程把话说出来"可以测，而后者是可复核性的下限。
"""

import json

import pytest

from engine.knowledge import canon, direction, provenance as prov
from engine.knowledge import rules_for


def _records():
    return direction.load()


def test_the_registry_validates_clean():
    """登记表本身必须自洽：引文摘要对得上、anchor 在引文里、字段不缺。"""
    problems = direction.validate()
    assert problems == [], problems


def test_every_entry_with_a_canon_locator_is_judged():
    """应判集合（有原典落点的条目）必须一条不落都判过——K7 覆盖率的硬要求。"""
    coverage = direction.coverage()
    assert coverage["missing"] == (), f"这些条目还没判：{coverage['missing']}"
    assert coverage["covered"] == coverage["total"]
    assert coverage["total"] > 0, "反证：应判集合不能是空的，否则这条测试没意义"


def test_astro_entries_are_all_judged():
    """星盘 18 条（P5-81 的 12 条 + P5-83 的 6 条）一条不落都判过。"""
    astro = [rule.id for rule in rules_for("astro")]
    assert astro, "反证：星盘条目必须还在表里"
    missing = [rule_id for rule_id in astro if rule_id not in _records()]
    assert not missing, f"这些星盘条目还没判同向性：{missing}"
    for rule_id in astro:
        assert direction.grade_for(rule_id) == prov.GRADE_PARTIAL, rule_id


def test_every_verdict_is_one_of_the_four():
    strong = set(direction.VERDICTS)
    for rule_id, records in _records().items():
        for record in records:
            assert record["verdict"] in strong, (rule_id, record["verdict"])


def test_verdicts_map_into_the_protocol_vocabulary():
    """判定 → 档位 的四个值必须都是协议认识的档位。

    这条防的是"两套词表悄悄分叉"：`docs/67` 写的档位名与 `provenance.GRADES`
    是两处字符串，改一边不改另一边，报告里就会出现一个谁都没定义的档位。
    """
    for verdict, grade in direction.GRADE_BY_VERDICT.items():
        assert grade in prov.GRADES, (verdict, grade)


def test_support_and_reverse_and_offtopic_are_distinct_grades():
    """`反向` 与 `无对应` 必须是两个不同的档位。

    把两者合成一个（都是"原文没支持我们"）会让"原文说了反话"这种**证据**
    与"我们引错了段"这种**错误**看起来一样，报告就没法区分该修哪一处。
    """
    grades = set(direction.GRADE_BY_VERDICT.values())
    assert len(grades) == len(direction.VERDICTS)
    assert direction.GRADE_BY_VERDICT[direction.VERDICT_REVERSE] != \
        direction.GRADE_BY_VERDICT[direction.VERDICT_NONE]


def test_anchor_must_be_verbatim_in_the_quote():
    """每条判定的 anchor 必须逐字出现在该段引文里（去空白后比较）。

    这不只是格式检查：anchor 是"为什么这样判"的唯一可复核证据。
    判定人可以错，但错在哪个字上必须看得见。
    """
    for rule_id, records in _records().items():
        for record in records:
            quote = canon.load_index(record["book"])["entries"][record["paragraph"]]["quote"]
            flat_quote = "".join(quote.split())
            flat_anchor = "".join(record["anchor"].split())
            assert len(flat_anchor) >= direction.MIN_ANCHOR_CHARS, (rule_id, record["anchor"])
            assert flat_anchor in flat_quote, (rule_id, record["anchor"])


def test_quote_digest_matches_so_old_verdicts_go_stale():
    """引文摘要必须与索引现在的引文一致——引文一改，判定立即过期。

    这里用一条**伪造的旧摘要**证明检查真的会动：如果 `validate()` 只看字段在不在，
    这条反证会让它变红。
    """
    records = _records()
    rule_id = sorted(records)[0]
    broken = {rule_id: [dict(records[rule_id][0], quote_sha256="0" * 64)]}
    problems = direction.validate(broken)
    assert any("过期" in item for item in problems), problems


def test_missing_anchor_is_rejected():
    """没有 anchor 的判定必须被拒——判 `支持` 却拿不出原文，那就是没判。"""
    records = _records()
    rule_id = sorted(records)[0]
    broken = {rule_id: [dict(records[rule_id][0], anchor="")]}
    problems = direction.validate(broken)
    assert any("anchor 少于" in item for item in problems), problems


def test_weak_support_must_say_what_is_missing():
    """`弱支持` 的 `why` 里必须写出「缺」哪一环（规程 §9-3 的机械挡板）。"""
    for rule_id, records in _records().items():
        for record in records:
            if record["verdict"] != direction.VERDICT_WEAK:
                continue
            assert "缺" in record["why"], f"{rule_id}: 弱支持没写缺哪一环"


def test_offtopic_entries_lose_the_k1_credit_but_stay_in_the_denominator():
    """判 `无对应` 的条目：档位=落点不对题、K1 分子不算、分母照留。

    这是本轮唯一的"分数会下降"的口径，所以必须是一条可复跑的断言，
    而不是报告里的一句话。
    """
    offtopic_rules = [rule_id for rule_id, records in _records().items()
                      if direction.verdict_for_from(records) == direction.VERDICT_NONE]
    assert offtopic_rules, "反证：必须至少有一条无对应，否则这条测试是空的"
    entries = {entry.entry_id: entry for entry in prov.entries()}
    for rule_id in offtopic_rules:
        entry = entries[rule_id]
        assert entry.grade == prov.GRADE_OFFTOPIC, rule_id
        assert entry.counts_in_k1 is True, f"{rule_id}: 分母不该缩水"
        assert entry.locator_kind == prov.LOCATOR_PARAGRAPH, rule_id
        assert entry.credits_k1 is False, f"{rule_id}: 不对题的段落不该拿 K1 的分"
        assert entry.validate() == [], (rule_id, entry.validate())


def test_reverse_entries_still_credit_k1():
    """判 `反向` 的条目**仍算** K1 命中：反证也是真落点。

    反过来做（把反证踢出 K1）会让"引了一段反驳自己的原文"变成吃亏的事，
    于是最省力的策略就是别引反证——那正好是本项目最想避免的结果。
    """
    reverse_rules = [rule_id for rule_id, records in _records().items()
                     if direction.verdict_for_from(records) == direction.VERDICT_REVERSE]
    assert reverse_rules, "反证：必须至少有一条反向，否则这条测试是空的"
    entries = {entry.entry_id: entry for entry in prov.entries()}
    for rule_id in reverse_rules:
        entry = entries[rule_id]
        assert entry.grade == prov.GRADE_REVERSE, rule_id
        assert entry.credits_k1 is True, rule_id


def test_multi_locator_entries_take_the_strongest_verdict():
    """一条条目引多段时取最强判定，但每段判定都留着（`verdicts` 字段）。"""
    multi = {rule_id: records for rule_id, records in _records().items()
             if len(records) > 1}
    assert multi, "反证：必须至少有一条多段落条目，否则这条测试是空的"
    for rule_id, records in multi.items():
        effective = direction.verdict_for(rule_id)
        assert effective is not None
        assert len(effective["verdicts"]) == len(records)
        assert effective["verdict"] in {record["verdict"] for record in records}


def test_registry_lives_outside_the_canon_directory():
    """登记表**不能**放在 `data/canon/`：那里每个 json 都会被当成一本典籍索引。

    这条测试守的是一个具体的坑：`canon.load_all_indexes()` 只跳过 `terms.json`，
    登记表混进去会直接抛「缺 book 或 entries」，而那个函数是 K1 分母的来源。
    """
    assert direction.DIRECTION_PATH.parent.name != "canon"
    indexes = canon.load_all_indexes()
    assert all(isinstance(entries, dict) for entries in indexes.values())


def test_k7_counts_are_consistent_with_the_records():
    """K7 的四类计数必须与登记表逐条数出来的一致。"""
    coverage = direction.coverage()
    expected = {verdict: 0 for verdict in direction.VERDICTS}
    for records in _records().values():
        expected[direction.verdict_for_from(records)] += 1
    assert coverage["counts"] == expected


def test_verdict_without_record_returns_none_not_a_default():
    """没判过的条目取档位必须返回 None——不许给默认档位。

    给默认档位等于"没判"看起来像"判过了"，而这正是 P5-5 当初不敢给
    八字/紫微「原典直引」的那个问题。
    """
    assert direction.grade_for("zw.不存在.的条目") is None
    assert direction.anchors("zw.不存在.的条目") is False
    assert direction.describe("zw.不存在.的条目") is None
    assert direction.payload("zw.不存在.的条目") is None


def test_exactly_one_wording_per_verdict():
    """四种判定都必须有一句给读者看的话，且四种措辞互不相同。

    这挡的是"新加一种判定却忘了写话术"——那时报告里会出现一句空白，
    而空白比说错话更难被发现。
    """
    notes = {direction._NOTE_BY_VERDICT[verdict].format(anchor="同一个锚点")
             for verdict in direction.VERDICTS}
    assert len(notes) == len(direction.VERDICTS), notes
    for verdict in direction.VERDICTS:
        record = {"verdict": verdict, "anchor": "测试锚点"}
        assert direction._NOTE_BY_VERDICT[verdict].format(anchor="测试锚点")
        assert direction.GRADE_BY_VERDICT[verdict]
        del record


def test_the_hit_payload_carries_the_verdict_into_the_prompt():
    """命中条目必须带 `origin`：判定要跟着数据进提示词。

    这是本批唯一"改变模型看到什么"的接口。若它断了，`反向` 的条目会被当成
    支持去写报告——数据没错、判定没错、只有接线断了，而这种断法最难发现。
    """
    from engine.knowledge.match import match as run_match

    # 挑一条"谓词全是「宫有星」且有判定"的紫微条目，才能用最小假盘精准命中它。
    # 不挑"随机一条反向"：反向的廉贞要好几条谓词同时成立，假盘造不出真结构，
    # 那样测的就不是接线而是我的造盘手艺。
    candidates = [rule for rule in rules_for("ziwei")
                  if rule.id in _records()
                  and rule.when
                  and all(pred[0] == "宫有星" for pred in rule.when)]
    assert candidates, "反证：必须存在可用最小假盘命中的已判条目"
    target = candidates[0]
    # 宫名先按谓词里出现过的全建出来（空的）：`holds()` 对"宫里没有这个宫名"是抛错
    # 而不是返回不命中，所以假盘缺一个宫名会让整次 match 炸掉。
    names = {pred[1] for rule in rules_for("ziwei") for pred in rule.when
             if pred[0] in ("宫有星", "宫无主星")}
    chart = {"palaces": [{"name": name, "major_stars": [], "minor_stars": [],
                          "adjective_stars": []} for name in sorted(names)],
             "shensha": {"list": []}, "day_master_strength": {}}
    for _, palace, star in (pred for pred in target.when):
        for slot in chart["palaces"]:
            if slot["name"] == palace:
                slot["major_stars"].append({"name": star})

    hits = run_match(chart, rules_for("ziwei"))
    hit = next((item for item in hits if item["id"] == target.id), None)
    assert hit is not None, f"{target.id} 没命中"
    expected = direction.verdict_for(target.id)
    assert hit["origin"]["verdict"] == expected["verdict"]
    assert hit["origin"]["grade"] == direction.GRADE_BY_VERDICT[expected["verdict"]]
    assert expected["anchor"] in hit["origin"]["note"]
