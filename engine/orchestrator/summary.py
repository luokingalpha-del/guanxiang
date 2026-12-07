"""盘面摘要（一行字说明"盘真的排出来了"）。

原先和状态机一起住在 `machine.py`。选择式流程不追问、不分状态，
但"给我一句话概括这张盘"这件事两边都要用，所以独立出来。
"""

from __future__ import annotations

KIND_LABEL = {"bazi": "八字", "ziwei": "紫微", "astro": "西方星盘", "tarot": "塔罗",
              "zodiac": "太阳星座", "gua": "卦象"}


def _bazi_summary(chart: dict) -> str:
    pills = chart.get("pillars") or {}
    # `get("ganzhi", "")` 在"键在、值是 None"时仍然返回 None：
    # 时辰未知（L3）的时柱就是这种形状，于是 join 直接 TypeError → /api/chart 500。
    # 用户只是点了「时辰未知」，不该拿到一个空指针。
    ganzhi = " ".join((pills.get(k) or {}).get("ganzhi") or ""
                      for k in ("year", "month", "day", "time")).strip()
    verdict = (chart.get("day_master_strength") or {}).get("verdict", "")
    cands = (chart.get("pattern") or {}).get("candidates") or []
    pattern = cands[0].get("pattern", "") if cands else ""
    return " · ".join(x for x in (ganzhi, verdict, pattern) if x) or "八字盘"


def _ziwei_summary(chart: dict) -> str:
    core = chart.get("core") or {}
    branch = core.get("soul_branch", "")
    stars: list[str] = []
    for palace in chart.get("palaces") or []:
        if palace.get("branch") == branch:
            stars = [s.get("name", "") for s in (palace.get("major_stars") or [])]
            break
    # 流年：引擎早能算，但只在解读路径补上之后这里才有值（见 oneshot._charts_of）
    liunian = chart.get("liunian") or {}
    target = liunian.get("target") or {}
    year_ganzhi = target.get("year_ganzhi") or ""
    tai_sui = (liunian.get("tai_sui") or {}).get("branch") or ""
    flow = f"流年{year_ganzhi}" if year_ganzhi else ""
    if flow and tai_sui:
        flow += f"·命宫{tai_sui}"
    parts = [f"命宫{branch}" if branch else "", "".join(stars),
             core.get("five_elements", ""), flow]
    return " · ".join(x for x in parts if x) or "紫微盘"


def _astro_summary(chart: dict) -> str:
    angles = chart.get("angles") or {}
    parts = []
    up = angles.get("上升") or {}
    mc = angles.get("天顶") or {}
    if up:
        parts.append(f"上升{up.get('sign', '')}{round(float(up.get('deg_in_sign', 0)), 2)}°")
    if mc:
        parts.append(f"天顶{mc.get('sign', '')}{round(float(mc.get('deg_in_sign', 0)), 2)}°")
    sun = next((p for p in chart.get("planets") or [] if p.get("name") == "太阳"), None)
    if sun:
        parts.append(f"太阳{sun.get('sign', '')}第{sun.get('house', '')}宫")
    return " · ".join(parts) or "星盘"


def tarot_cards(chart: dict) -> list[dict]:
    """把引擎的牌结构统一成前端能直接画的样子。

    引擎给的是 `{position, card, orientation, is_major}`——不是 `name/reversed`。
    这里做一次显式映射，而不是让前端去猜字段名；猜错的表现就是"牌面空白"。

    `asks` 顺带带上：位置语义是引擎算好的确定知识（`engine/tarot/spreads.py`），
    前端把"这一位在问什么"直接写在牌下面，用户才看得出「交叉」不是"对方的想法"。

    `source` 是这张牌的出处层（`engine/tarot/meanings.py`）：`"waite-1911"` 表示正位牌义
    能在 Waite 1911 的对应条目指到，`"self-authored"` 表示是我们自己写的现代读法。
    界面上要能说出这句话，否则"牌义来自原典"就只是一句宣称（docs/62 §7）。
    真源在 `meanings.source_of`（缺牌抛错）；这里渲染遇到不认识的牌名给空串，
    不让一个手工拼坏了的盘把报告页打成 500——**不认识的牌不能冒充有出处**。

    `reference` 是这张牌的韦特原文块（`engine/tarot/reference.py::card_text`）的**展示
    形状**：逐字引文 + 出处 + 同向性档位。**两个页面都从这里拿**——阅读页的 chart 事件
    （`oneshot._card_payload`）与报告页的 view（`viewmodel.tarot_view`）都调用本函数，
    所以牌上只有一个 `reference` 键、只有一种形状。裁剪放在
    `reference.display_block`（同一个定义），不在这里各写一套：
    同一个字段在两页长得不一样，读者会以为其中一处更权威。
    """
    from engine.tarot import reference as tarot_reference
    from engine.tarot.meanings import MEANINGS

    asks = {p.get("name"): p.get("asks") for p in chart.get("positions") or []}
    # 原文块与 `draw.cards` 同序等长（`reference.texts_for` 按位生成），所以按**位**配；
    # 配上之后再核一次牌名，对不上就不挂（这一张没有原文块，界面整块不渲染），
    # 而不是把 A 牌的引文挂到 B 牌名下——那种错比"没有原文"贵得多，
    # 读者会照着一段不相关的英文去核对结论。
    blocks = (chart.get("texts") or {}).get("cards") or []
    cards = []
    for index, item in enumerate((chart.get("draw") or {}).get("cards") or []):
        orientation = item.get("orientation") or ""
        reversed_ = orientation == "逆位" or item.get("reversed") is True
        position = item.get("position") or ""
        name = item.get("card") or item.get("name") or ""
        card = {
            "position": position,
            "name": name,
            "reversed": reversed_,
            "is_major": bool(item.get("is_major")),
            "asks": asks.get(position) or "",
            "source": (MEANINGS.get(name) or {}).get("source", ""),
        }
        block = blocks[index] if index < len(blocks) else None
        if block and block.get("card") == name:
            card["reference"] = tarot_reference.display_block(block)
        cards.append(card)
    return cards


def _tarot_summary(chart: dict) -> str:
    draw = chart.get("draw") or {}
    shown = "、".join(f"{c['name']}{'逆' if c['reversed'] else '正'}"
                     for c in tarot_cards(chart) if c["name"])
    spread = draw.get("spread_name") or draw.get("spread") or ""
    return " · ".join(x for x in (spread, shown, f"seed {draw.get('seed')}") if x) or "塔罗"


def _zodiac_summary(facts: dict) -> str:
    parts = [facts.get("sign", ""),
             f"{facts.get('element', '')}象" if facts.get("element") else "",
             f"{facts.get('modality', '')}宫" if facts.get("modality") else "",
             f"守护{facts['ruler']}" if facts.get("ruler") else "",
             f"太阳区间 {facts['range']}" if facts.get("range") else ""]
    return " · ".join(x for x in parts if x) or "太阳星座"


def _gua_summary(record: dict) -> str:
    """一行说明"卦真的起出来了"：本卦 / 动爻 / 变卦 / 倾向。

    只拼盘里现成的字段，不做任何推断——这一行会和卦象卡并排显示，
    它要是先"解读"了一句，下面的解读就变成重复。
    """
    cast = record.get("cast") or {}
    body_use = cast.get("body_use") or {}
    leaning = (body_use.get("relation") or {}).get("leaning") or ""
    changed = (cast.get("changed") or {}).get("full") or ""
    parts = [
        cast.get("primary_text") or "卦",
        "、".join(cast.get("moving_labels") or []) or "无动爻",
        f"变{changed}" if changed else "",
        leaning,
    ]
    return " · ".join(x for x in parts if x) or "卦象"


SUMMARY = {"bazi": _bazi_summary, "ziwei": _ziwei_summary,
           "astro": _astro_summary, "tarot": _tarot_summary,
           "zodiac": _zodiac_summary, "gua": _gua_summary}


# ── 取用三法的展示形状（P5-41）─────────────────────────────────────────────
# 引擎早就算好了三种取法（`engine/bazi/strength.py::yongshen_variants`），
# 但此前没有任何页面专门讲它：分歧只由引擎补一行到「边界」。
# 这一层是**展示形状**，只定义一次，两个页面从同一处拿（照 `tarot_cards` 的先例：
# 同一字段在两页长得不一样，读者会以为其中一处更权威）。
#
# 三条不变量（`tests/test_p541_report_yongshen_and_judgments.py` 逐条钉住）：
# ① 取什么 / 依据 / 边界**逐字**来自 `yongshen.candidates`，不概括、不重写；
# ② **不替用户裁决**：只并列，不给"最终用神"。谁主谁从是流派主张（docs/68 §5 第 2 条
#    已按 A「永不裁决」既成事实处理），所以块尾那句产品口径是固定文案，
#    不许被改写成"综合来看建议只取 X"；
# ③ 无分歧时不硬造分歧说明（`divergence` 为空就整段不出现；
#    没有分歧句也不是"引擎没意见"——一致这一档自己也分三句，见下面那一节）。

# 传统三法。顺序固定：扶抑是顶层 `favorable` 的取法，先列它，
# 读者才知道报告其它地方那个"喜用"是谁的口径。
YONGSHEN_METHODS = ("扶抑", "调候", "通关")
YONGSHEN_METHOD_FIELDS = ("method", "available", "favorable", "basis", "scope")
YONGSHEN_FIELDS = ("rows", "agrees", "divergence", "season", "note", "verdict_note")

# 扶抑的边界：它只看力量，不看季节（`strength._fuyi` 的取用口径）。
FUYI_SCOPE = "按力量取用，不看季节"

# 某一法**本盘不出**时给读者的边界句。两句都是引擎自己的判定条件，不是我们补的结论：
# 调候只论冬暖夏润、春秋不硬给用神（`strength.tiaohou_candidate` 的注释与返回 None 分支）；
# 通关只覆盖「身弱且官杀为全局最重取印」一格（`strength.tongguan_candidate`）。
# 换个说法讲这两句会让界面比引擎走得更远，所以照引擎的条件写，不再解释。
METHOD_ABSENT_SCOPE = {
    "调候": "本盘不作调候论：只有冬月论暖、夏月论润，春秋两季不硬给用神",
    "通关": "本盘不属通关那一格：只有「身弱且官杀为全局最重」才取印化杀生身",
}

# 产品口径（docs/68 §5-2 的 A 口径）。**这句话是给读者看的定心丸，不是建议**：
# 报告不裁决不等于报告没意见，而是把"谁主谁从"这件事还给读者与流派。
VERDICT_LINE = "谁主谁从是流派主张，本报告不替你裁定。"
# ── 一致句：`agrees` 的语义在 P5-43 改过，文案必须分档 ──────────────────────
# 旧 `agrees` 是"各法候选集合相等"，而扶抑给 2–3 个、调候/通关各给 1 个，
# 集合永不可能相等——旧 `agrees=True` 只等价于"只有扶抑一法出了候选"。
# 旧文案「本次已出的取法结论一致」就是被那条判据逼出来的降级话：它读起来像
# "三法算出了同一个答案"，而真相是另外两法本盘不作论。
#
# 新判据是"各法**主用神**（`favorable[0]`，见 `strength.primary_of`）是否重合"，
# 于是"没有分歧"这一档自己也分三句，各说各的真话（第四档是有分歧的 VERDICT_LINE）：
# ① 多法出候选且主用神重合 → 才配说"一致"，但仍须交代只是**主用神**一致：
#    次要候选各法不同（扶抑身强给 3 个、调候只给 1 个），说成"结论一致"就又过了头。
# ② 只有一法出候选 → 这是**空真**：没有第二个说法可以不一致。必须写成"只有一法"，
#    否则等于把旧缺陷换句话留着。
# ③ 日主判**中和** → 扶抑自己写着「不显急需之用神」（`strength._fuyi`），此时它
#    `favorable[0]` 只是顺序结果，说成"扶抑的主用神"就是替引擎改口。这一档只说
#    "没有相反的取舍"，并**明确**不把它算作"主用神一致"——不加这一档的后果是：
#    同一屏上扶抑那行的依据写着"不显急需之用神"，我们的脚注却说"主用神一致"，
#    读者只能信更响的那句。
AGREES_LINE = ("本次已出的取法（{methods}）主用神一致，都落在「{on}」；"
               "各法的次要候选不尽相同，依据见各行。")
SINGLE_METHOD_LINE = ("本次只有{method}一法出候选，其余取法本盘不作论（条件见各行）；"
                      "没有第二种说法可以对照，这不是「三法一致」。")
NEUTRAL_VERDICT_LINE = ("本次已出的取法（{methods}）没有相反的取舍，都指向「{on}」；"
                        "但日主判中和，扶抑自己写着「不显急需之用神」——这一格只有先后，"
                        "没有非取不可的用神，所以这里不把它算作「主用神一致」。")
LEGACY_NOTE = "本盘是并列取法之前的旧盘，只带扶抑一种取法。"


def yongshen_methods(chart: dict) -> dict | None:
    """`yongshen` → 三法并列的展示块；盘里没有取用数据就返回 None（界面整块不渲染）。

    为什么要逐法占一行、连"本盘不出"也占一行：只列引擎真给出的那几行时，
    读者看到一行会以为"只有这一种取法"，而真相是另两法**判过但不出**
    （或旧盘根本没有并列取法）。把"没出"和"没算"分开说清，才不会把
    "这一法本盘不适用"读成"这一法我们不会"。

    `verdict_note` 有四档，判据是引擎的 `agrees` / `agree_on`（P5-43 起是"各法主用神
    是否重合"，此前是"候选集合相等"，见 `strength.yongshen_variants`）：

    - 有 `divergence` → `VERDICT_LINE`（一个字都不许改的那句）；
    - 只出一法 → `SINGLE_METHOD_LINE`：说清"只有一法，无从对照"，不许写成"一致"；
    - 多法且 `agree_on` 有值、日主判**中和** → `NEUTRAL_VERDICT_LINE`：说"没有相反的
      取舍"，并明说不算"主用神一致"（扶抑那一格自己写着"不显急需之用神"）；
    - 多法且 `agree_on` 有值 → `AGREES_LINE`：说"主用神一致"并点名落在哪个五行，
      同时交代次要候选各法不同。

    旧盘（P5-43 之前存进会话）没有 `agree_on`：**不**声称主用神一致。旧盘的
    `agrees=True` 在旧判据下必然只出了扶抑一法，所以它走"只有一法"那一档——那句话在
    新旧判据下都成立（都是空真），不算改口。旧盘里 `agrees=False` 的那些，多数是旧判据
    把"扶抑与通关同取一个印"也判成了分歧，于是会保守地显示成有分歧：这不说假话
    （`divergence` 逐字列着各法自己的取法与依据），只是比新判据更保守；要按新口径
    得重排这张盘。
    """
    ys = (chart or {}).get("yongshen") or {}
    if not isinstance(ys, dict) or not ys:
        return None
    candidates = ys.get("candidates")
    # `candidates` 存在 = 引擎跑过三法（P5-34b 之后）；只有顶层 `favorable` = 旧盘。
    evaluated = isinstance(candidates, list) and bool(candidates)
    by_method: dict[str, dict] = {}
    for cand in candidates if isinstance(candidates, list) else []:
        if isinstance(cand, dict) and cand.get("method"):
            by_method.setdefault(str(cand["method"]), cand)

    rows: list[dict] = []
    for method in YONGSHEN_METHODS:
        cand = by_method.get(method)
        if cand is not None:
            rows.append({
                "method": method,
                "available": True,
                # 引文一字不改：`favorable` / `basis` / `scope` 原样搬，不截断不概括。
                "favorable": [str(item) for item in (cand.get("favorable") or [])],
                "basis": str(cand.get("basis") or ""),
                "scope": str(cand.get("scope") or ""),
            })
            continue
        if evaluated:
            rows.append({"method": method, "available": False, "favorable": [],
                         "basis": "", "scope": METHOD_ABSENT_SCOPE[method]})
        elif method == "扶抑" and ys.get("favorable"):
            # 旧盘的顶层 `favorable` 按口径就是扶抑（`strength.yongshen` 的 docstring：
            # 顶层保留扶抑是为了向后兼容）。其余两法旧盘没算过，不替它补一行。
            rows.append({
                "method": method,
                "available": True,
                "favorable": [str(item) for item in ys.get("favorable") or []],
                "basis": str(ys.get("basis") or ""),
                "scope": FUYI_SCOPE,
            })

    divergence = str(ys.get("divergence") or "")
    # 出了候选的那几法（旧盘只有扶抑一行）。数条数是为了把"多法主用神一致"与
    # "只有一法、无从对照"分成两句——这两件事旧文案混成了一句，正是本批要修的地方。
    available = [row["method"] for row in rows if row["available"]]
    agree_on = str(ys.get("agree_on") or "")
    # 中和只能读引擎自己的判词（`day_master_strength.verdict`），不在这里重算强弱。
    verdict = str(((chart or {}).get("day_master_strength") or {}).get("verdict") or "")
    if divergence:
        verdict_note = VERDICT_LINE
    elif not (evaluated and ys.get("agrees") is True):
        # 两句话都不说：既不能声称一致（`agree_on` 缺失 = 旧盘没按新判据算过，
        # 或引擎真判出了不一致），也没有分歧句可并列（divergence 为空）。
        verdict_note = ""
    elif len(available) == 1:
        verdict_note = SINGLE_METHOD_LINE.format(method=available[0])
    elif agree_on and verdict == "中和":
        verdict_note = NEUTRAL_VERDICT_LINE.format(
            methods="、".join(available), on=agree_on)
    elif agree_on:
        verdict_note = AGREES_LINE.format(methods="、".join(available), on=agree_on)
    else:
        verdict_note = ""
    return {
        "rows": rows,
        # 三态：True/False = 引擎判过各法**主用神**是否重合；None = 旧盘没带并列取法。
        # 界面**不**用这个字段决定要不要写分歧段，用的是 `divergence` 有没有字——
        # 否则旧盘会凭空多出一段"取法不一致"。
        "agrees": bool(ys.get("agrees")) if evaluated else None,
        "divergence": divergence,
        "season": str(ys.get("season") or ""),
        "note": str(ys.get("note") or (LEGACY_NOTE if not evaluated else "")),
        "verdict_note": verdict_note,
    }


# 原典判据一行的字段集。真源是 `engine/reading/judgment_cards.py::resolve`
# （解读页的「原典依据（N）」用的就是它），这里不另裁一份——报告页与解读页
# 对同一条判据必须是同一个形状、同一份数据。
#
# `quote` 是原书逐字原文，`reading` 是我们的读法（`evidence.text`），两者同形状并排：
# 少一个，报告页就只能把我们的读法当原文画（那正是这一批在修的病）。
# `verbatim` 不进这一行——`resolve` 只输出 `verbatim` 为真的行，这个字段在这里恒为真，
# 摆出来只会让人以为"false 的那些去哪了"（答案是：写手材料里有，读者侧没有）。
JUDGMENT_FIELDS = ("id", "claim", "quote", "reading", "lang", "source", "verdict", "grade")


def judgment_rows(charts: dict | None) -> list[dict]:
    """本会话可查原文与出处的判据（**不设条数上限**，与写手的 ≤6 条不同）。

    报告页是"事后可核"的产物：写手只拿到前几条（`cards_from` 每体系上限 6），
    报告却要能把这张会话命中的判据全摆出来——少列一条，读者就会以为
    那一条不存在。条数在这里不受限，裁剪只在写手那一侧发生。

    形状直接用 `judgment_cards.resolve`：解读页的卡片也走这个函数，
    所以"两页同一条判据逐字段相等"是构造上成立的，再由测试逐字段比一遍钉住。
    也因此这里只含**有原文**的条目（`verbatim` 为真）：`resolve` 过滤掉了
    只有通行说法的那一档（星座 36 条是它唯一的材料，但那不是"原典"）。
    """
    from engine.reading.judgment_cards import index_of, resolve

    return resolve(list(index_of(charts)), charts)
