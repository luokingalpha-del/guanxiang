"""卦记录（`GuaRecord.to_dict()`）的**形状契约**：键集精确、同一事实只有一个真源。

为什么单独开一个文件：`test_gua.py` 管"卦算得对不对"，`test_ruleset_cards.py`
管"口径文档与键集同步"，这里只管 payload 的**结构本身**——哪些键存在、
同一个事实在 payload 里有几份。这类缺陷不会让任何既有断言变红：
它只会让下游在某个凌晨各读一个字段，然后两份值不等。

四条断言的分工：

1. 顶层键集合 == 显式清单：增删都要来改这里的一行，逼后来者做决定，
   而不是"顺手加一个字段"；
2. 顶层与 `declaration` **不重名**：`system`/`method` 曾经就是这个形状
   （两处同值，谁也不知道该信哪个）；
3. 顶层任何块里都不许出现与 `declaration` 同值的标量，除非登记在
   `DERIVED_FROM_DECLARATION` 里并说清它为什么是"派生"——防止重名禁住了、
   换个名字又抄一份；
4. 登记成派生的那两对必须真的相等（否则登记表会变成免死金牌）。

**不在这里**重复的两条：
- 三种起卦方式的顶层键集一致 —— `test_ruleset_cards.py` 的
  `test_gua_key_set_does_not_depend_on_method` 已经钉住，写第二份清单只会漂；
- 顶层键的**顺序** —— `test_ruleset_cards.py` 的幂等测试（重跑导出脚本逐字节相同）
  已经把顺序钉在 docs/57 的"值"列上，这里再钉一次是重复。
"""

from __future__ import annotations

import pytest

from engine.gua.record import GuaRequest, build

# 三种起卦方式各一份合法输入。刻意都在同一时刻同一地点：
# 唯一变量是起卦方式，键集/派生关系的差异就只可能来自方式本身。
REQUESTS = {
    "时间卦": GuaRequest(method="时间卦", when="2026-11-30 15:22", place="北京"),
    "数字卦": GuaRequest(method="数字卦", when="2026-11-30 15:22", place="北京",
                        numbers=[8, 8, 1]),
    "摇卦": GuaRequest(method="摇卦", when="2026-11-30 15:22", place="北京",
                      throws=[7, 8, 9, 6, 7, 8]),
}

# `to_dict()` 的顶层键，精确清单。改这里之前先回答一句：这个事实在别处已经有了吗？
# 注意 `system`/`method` **不在**这里——它们住在 `declaration` 里（见模块 docstring）。
TOP_LEVEL_KEYS = frozenset({
    "declaration",
    "when",
    "place",
    "true_solar",
    "lunar",
    "raw",
    "cast",
    "texts",
    "anchors",
    "uncertain",
    "textual",
    "warnings",
})

# 声明块的键，同样精确列出：防止"顶层删掉了、声明块里又长出第三份"。
DECLARATION_KEYS = frozenset({"system", "method", "method_source", "reading", "note"})

# 允许存在的同值对：`(payload 里的路径, declaration 里的路径)`。
# 只许放**派生**关系——即代码里确实是从 declaration 取的值，不是各写一份字面量。
# 今天只有这两对：锚点是给 `[卦.体系=…]` 这类引用核对用的扁平块，值必须与
# 声明块逐字相同（`api/report.py` 的「起卦」总览行读的正是锚点）。
DERIVED_FROM_DECLARATION = {
    ("anchors.体系", "declaration.system"),
    ("anchors.起卦方式", "declaration.method"),
}


@pytest.fixture(scope="module", params=sorted(REQUESTS), ids=lambda name: name)
def payload(request) -> dict:
    """按起卦方式参数化的成品 payload；同一个模块内只算一次。"""
    return build(REQUESTS[request.param]).to_dict()


def _scalar_leaves(node: object, prefix: str) -> dict[str, object]:
    """把嵌套结构摊成 {路径: 标量}。只下钻 dict/list，标量原样保留。

    路径形如 `cast.body_use.relation.kind`、`raw.numbers[0]`——报错时要能直接
    指到"哪两个字段同值"，只说"有重复"等于没说。
    """
    if isinstance(node, dict):
        out: dict[str, object] = {}
        for key, value in node.items():
            out.update(_scalar_leaves(value, f"{prefix}.{key}" if prefix else str(key)))
        return out
    if isinstance(node, (list, tuple)):
        out = {}
        for index, value in enumerate(node):
            out.update(_scalar_leaves(value, f"{prefix}[{index}]"))
        return out
    return {prefix: node}


def _duplicate_pairs(payload: dict) -> list[tuple[str, str, object]]:
    """找出"顶层某处的标量 == 声明块某处的标量"的所有配对。

    声明块自己的 `method` 必然与 `method_source` 里那段文字同源（同一句话的
    两个写法），所以声明块内部不下钻比较——只比"顶层 vs 声明块"。
    """
    declared = _scalar_leaves(payload["declaration"], "declaration")
    by_value: dict[object, list[str]] = {}
    for path, value in declared.items():
        try:
            by_value.setdefault(value, []).append(path)
        except TypeError:                  # 不可哈希的标量（理论上不会有）直接跳过
            continue
    pairs: list[tuple[str, str, object]] = []
    for key, block in payload.items():
        if key == "declaration":
            continue
        for path, value in _scalar_leaves(block, key).items():
            for declared_path in by_value.get(value, ()):  # type: ignore[arg-type]
                pairs.append((path, declared_path, value))
    return pairs


class TestKeySets:
    """键集必须精确等于代码里声明的清单：多一个少一个都红。"""

    def test_top_level_keys_are_exact(self, payload):
        actual = frozenset(payload)
        assert actual == TOP_LEVEL_KEYS, (
            "卦记录顶层键集合变了。\n"
            f"  多出（先问：这个事实别处已经有了吗？）：{sorted(actual - TOP_LEVEL_KEYS)}\n"
            f"  少了（下游可能正在读）：{sorted(TOP_LEVEL_KEYS - actual)}\n"
            "改键集要同步：docs/57 的卦一节、_tools/export_ruleset_docs.py 的 NOTES、"
            "本文件的清单，三处一起改。"
        )

    def test_declaration_keys_are_exact(self, payload):
        assert frozenset(payload["declaration"]) == DECLARATION_KEYS, (
            "声明块的键集合变了：" f"{sorted(set(payload['declaration']) ^ DECLARATION_KEYS)}")

    def test_top_level_does_not_reuse_declaration_key_names(self, payload):
        """顶层与声明块不许重名——重名就是"同一件事两个入口"的入口。"""
        shared = sorted(set(payload) & set(payload["declaration"]))
        assert shared == [], (
            f"这些键在顶层和 `declaration` 里各有一份：{shared}。"
            "同一个事实只能有一处，另一处要么删掉、要么改名说清用途（例如判别位叫 `kind`）"
        )

    def test_declaration_key_set_is_the_same_for_all_methods(self):
        """声明块的键集与起卦方式无关（顶层那条由 test_ruleset_cards 钉住）。"""
        sets = {name: frozenset(build(request).to_dict()["declaration"])
                for name, request in REQUESTS.items()}
        assert len(set(sets.values())) == 1, f"三种起卦方式的声明块键集不一致：{sets}"


class TestSingleSourceOfTruth:
    """同一个事实只许有一个真源：值层面的重复也要拦，不只是键名。"""

    def test_no_value_is_copied_out_of_the_declaration(self, payload):
        unexpected = [pair for pair in _duplicate_pairs(payload)
                      if (pair[0], pair[1]) not in DERIVED_FROM_DECLARATION]
        assert unexpected == [], (
            "这些字段与 `declaration` 里的字段同值，等于把一个事实存了两份：\n"
            + "\n".join(f"  {path} == {declared_path}（值 {value!r}）"
                        for path, declared_path, value in unexpected)
            + "\n要么删掉副本、改成读 `declaration`；要么它确实是派生值，"
            "就登记进本文件的 DERIVED_FROM_DECLARATION 并说清派生的理由"
        )

    def test_registered_derivations_really_match(self, payload):
        """登记表不是免死金牌：登记成"派生"的，值必须真的相等。"""
        leaves = _scalar_leaves(payload, "")
        for derived_path, declared_path in sorted(DERIVED_FROM_DECLARATION):
            assert derived_path in leaves, f"派生路径不存在：{derived_path}"
            assert declared_path in leaves, f"声明块路径不存在：{declared_path}"
            assert leaves[derived_path] == leaves[declared_path], (
                f"{derived_path} 与 {declared_path} 不一致："
                f"{leaves[derived_path]!r} != {leaves[declared_path]!r}——派生关系断了"
            )

    def test_anchors_track_the_declaration_for_every_method(self):
        """换起卦方式时，锚点的「起卦方式」必须跟着走（否则就是又存了一份）。"""
        for name, request in REQUESTS.items():
            built = build(request).to_dict()
            assert built["anchors"]["起卦方式"] == built["declaration"]["method"] == name
            assert built["anchors"]["体系"] == built["declaration"]["system"]
