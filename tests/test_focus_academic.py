"""第 6 个方向「学业」（`focus="academic"`）的全链路一致性。

## 为什么要一条**跨模块**的测试

`focus` 的取值散落在五处，彼此只靠注释约定"同一套取值"：

| 位置 | 少了 academic 会怎样 |
|---|---|
| `api/schemas.py::ReadingIn.focus` | 请求 422（会当场发现） |
| `engine/orchestrator/oneshot.py::FOCUS_LABEL` | 报告里的来由写成"看我的整体运势"（**不报错**） |
| `engine/tarot/questions.py` | 塔罗入口点「学业」得到空白卡片区（**不报错**） |
| `engine/reading/feedback.py::FOCUS_ORDER` | 反馈回路永远推不出这个方向（**不报错**） |
| `web/lib/reading.ts` | 结果页副标题回落成「整体」（**不报错**） |

后四种都是静默退化，所以这里把"五处一致"写成可执行的断言。

## 边界：学业 ≠ 成长

`academic`（升学/考试/求学/专业选择）与 `study`（学习成长，偏个人成长）是
**两个方向**：不合并、不改名、不共用同一张中文标签。这条也在下面钉住
（`test_study_is_not_relabelled_as_academic`）。

## 前端：仓库没有前端测试

`web/package.json` 没有 test 脚本，`web/` 下也没有任何 `*.test.ts(x)`
（`Get-ChildItem -Recurse -Filter *.test.* web` 为空），所以没有可加的前端测试
跑到 CI 里。这里退一步：Python 跑不了 TS 的类型检查，但能核对**字面量**——
`web/lib/reading.ts` 里那份 `Focus` 联合类型、`FOCUS_OPTIONS` 与 `FOCUS_LABEL`
必须和后端同序同标签（`TestFrontendList`）。

改动后已做的验证：
1. `cd web; .\\node_modules\\.bin\\tsc.cmd --noEmit` 退出码 0；`npm run build`
   "Compiled successfully"（7 页静态生成）；
2. 前端那三处字面量与顺序由 `TestFrontendList` 机器核对（把它删掉会红：
   手工删掉 `academic` 那两行做负控，断言如期失败）；
3. 后端 `/api/tarot/questions` 对 academic 返回 3 张卡（`TestTarotCards`）。

**没做**：浏览器里的目视检查——本会话没有浏览器自动化，所以「学业」标签的
排版、点击「换个方向再看」的交互属于**未核实**，需要有人点一遍。
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import get_args

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.schemas import ReadingIn, SynastryIn
from api.store import Store, set_store
from engine.orchestrator.oneshot import FOCUS_LABEL as ONESHOT_LABEL
from engine.orchestrator.oneshot import ReadingRequest, question_text
from engine.orchestrator.synastry_reading import FOCUS_TEXT
from engine.reading.feedback import FOCUS_LABEL as FEEDBACK_LABEL
from engine.reading.feedback import FOCUS_ORDER, rank_focus
from engine.tarot.questions import CARDS, FOCUS_LABEL as TAROT_LABEL, get_card

WEB_READING_TS = Path(__file__).resolve().parents[1] / "web" / "lib" / "reading.ts"


@pytest.fixture()
def client():
    """内存库：解读会落库，别写进仓库里的 app.db。"""
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as c:
        yield c
    set_store(None)


class TestFocusText:
    """`_focus_text()` 是报告与模型提示共用的那一句"这次看的是什么"。"""

    def test_chart_mode_says_it_in_plain_chinese(self):
        assert question_text(ReadingRequest(mode="chart", focus="academic")) == "看我的学业"

    def test_zodiac_mode(self):
        req = ReadingRequest(mode="zodiac", zodiac_sign="狮子", focus="academic")
        assert question_text(req) == "狮子座，想看学业"

    def test_tarot_without_a_question_uses_the_label(self):
        assert question_text(ReadingRequest(mode="tarot", focus="academic")) == \
            "围绕「学业」抽到的牌，请解读"

    def test_tarot_keeps_the_users_own_question(self):
        req = ReadingRequest(mode="tarot", focus="academic", question="考研二战要不要")
        assert question_text(req) == "围绕「考研二战要不要」抽到的牌，请解读"

    def test_gua_mode(self):
        assert question_text(ReadingRequest(mode="gua", focus="academic")) == \
            "围绕「学业」起了一卦，请解读"

    def test_it_is_not_the_overall_fallback(self):
        """`_focus_text` 对未知值回落成「整体运势」——academic 必须**不**走那条路。"""
        text = question_text(ReadingRequest(mode="chart", focus="academic"))
        assert "整体" not in text and "学业" in text


class TestWhitelist:
    def test_backend_whitelist_accepts_academic(self):
        values = get_args(ReadingIn.model_fields["focus"].annotation)
        assert "academic" in values

    def test_backend_whitelist_is_the_same_set_as_focus_order(self):
        """白名单不能比 FOCUS_ORDER 宽，也不能窄：宽了会静默空转，窄了前端按钮点不通。"""
        values = get_args(ReadingIn.model_fields["focus"].annotation)
        assert set(values) == set(FOCUS_ORDER)

    def test_api_accepts_academic_end_to_end(self, client):
        resp = client.post("/api/reading", json={
            "mode": "tarot", "card_id": "academic_major",
            "focus": "academic", "tier": "quick"})
        assert resp.status_code == 200, resp.text
        sid = resp.headers["x-session-id"]
        session = client.get(f"/api/session/{sid}").json()
        # 落库的议题就是 academic：反馈回路按这个字段分桶
        assert session["domain"] == "academic"

    def test_api_still_rejects_unknown_focus(self, client):
        """放宽成"任意字符串"是这次改动最容易被顺手做掉的事，所以钉一条反例。"""
        resp = client.post("/api/reading", json={
            "mode": "tarot", "card_id": "academic_major", "focus": "destiny"})
        assert resp.status_code == 422, resp.text

    def test_api_still_rejects_the_chinese_label(self, client):
        """用户看到的是「学业」，但发上去的必须是 key——写中文不算过关。"""
        resp = client.post("/api/reading", json={
            "mode": "tarot", "card_id": "academic_major", "focus": "学业"})
        assert resp.status_code == 422, resp.text

    def test_chart_entry_writes_the_question_in_plain_chinese(self, client):
        """三盘那条主路径也要过一遍：报告的来由与模型提示都读这一句。"""
        resp = client.post("/api/reading", json={
            "mode": "chart", "focus": "academic", "tier": "quick",
            "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                      "time_precision": "L0", "gender": "male", "birthplace": "北京"}})
        assert resp.status_code == 200, resp.text
        sid = resp.headers["x-session-id"]
        messages = client.get(f"/api/session/{sid}").json()["messages"]
        assert any("看我的学业" in m["text"] for m in messages), messages


class TestOneTableEverywhere:
    def test_all_engine_tables_hold_the_same_keys_in_the_same_order(self):
        assert list(ONESHOT_LABEL) == list(TAROT_LABEL) == list(FEEDBACK_LABEL) == list(FOCUS_ORDER)

    def test_academic_is_adjacent_to_study(self):
        order = list(FOCUS_ORDER)
        assert order.index("academic") + 1 == order.index("study"), order

    def test_academic_label_is_xueye(self):
        for table in (ONESHOT_LABEL, TAROT_LABEL, FEEDBACK_LABEL):
            assert table["academic"] == "学业"

    def test_study_is_not_relabelled_as_academic(self):
        """两个方向不许共用「学业」这个标签——否则「承接上次」里分不清该看哪块。"""
        for table in (ONESHOT_LABEL, TAROT_LABEL, FEEDBACK_LABEL):
            assert "学业" not in table["study"], (table["study"],)

    def test_feedback_ranking_can_reach_academic(self):
        """没记录时它也在名单里，且排在 study 之前（不是被漏掉的那一格）。"""
        order = [item["focus"] for item in rank_focus([])]
        assert "academic" in order
        assert order.index("academic") < order.index("study")


class TestTarotCards:
    def test_academic_has_three_cards(self):
        assert sum(1 for c in CARDS if c.focus == "academic") == 3

    def test_every_focus_still_has_exactly_three(self):
        """既有断言的重申：加方向时它是唯一会红的护栏，不许删、不许放宽。"""
        for focus in TAROT_LABEL:
            assert sum(1 for c in CARDS if c.focus == focus) == 3, focus

    def test_academic_cards_are_reachable_by_id(self):
        ids = [c.id for c in CARDS if c.focus == "academic"]
        assert all(get_card(cid) is not None for cid in ids)

    def test_endpoint_serves_academic_cards(self, client):
        data = client.get("/api/tarot/questions").json()
        assert "academic" in data["focus_order"]
        assert data["focus_label"]["academic"] == "学业"
        served = [c for c in data["cards"] if c["focus"] == "academic"]
        assert len(served) == 3
        # 前端按 focus 过滤后直接渲染文案，空文案等于一张点不动的卡
        assert all(c["text"].strip() and c["hint"].strip() for c in served)


class TestSynastryStaysOutOfIt:
    """合盘的 `focus` 是另一套取值（以哪张盘为主），别把生活方向搬进去。"""

    def test_synastry_whitelist_is_system_facing(self):
        values = get_args(SynastryIn.model_fields["focus"].annotation)
        assert set(values) == set(FOCUS_TEXT)
        assert "academic" not in values

    def test_synastry_still_rejects_a_life_focus(self, client):
        resp = client.post("/api/synastry/reading", json={
            "a": {"birth_date": "1990-05-20", "gender": "male"},
            "b": {"birth_date": "1991-06-11", "gender": "female"},
            "focus": "academic"})
        assert resp.status_code == 422, resp.text


@pytest.mark.skipif(not WEB_READING_TS.exists(), reason="只跑后端时没有 web/")
class TestFrontendList:
    """前端没有测试框架，这里只钉字面量与顺序（TS 类型检查靠 tsc/build）。"""

    def _source(self) -> str:
        # newline="" 保持原行尾：这个文件是 CRLF，读进来不该被改写
        return io.open(WEB_READING_TS, "r", encoding="utf-8", newline="").read()

    def _block(self, start: str) -> str:
        source = self._source()
        head = source.index(start)
        tail = source.index("];", head) if "OPTIONS" in start else source.index("};", head)
        return source[head:tail]

    def test_focus_union_has_academic(self):
        union = re.search(r"export type Focus = ([^;]+);", self._source()).group(1)
        assert re.findall(r'"([a-z]+)"', union) == list(FOCUS_ORDER)

    def test_options_list_shows_academic_between_money_and_study(self):
        values = re.findall(r'value: "([a-z]+)"', self._block("export const FOCUS_OPTIONS"))
        assert values == list(FOCUS_ORDER)

    def test_options_labels_match_the_backend(self):
        pairs = dict(re.findall(r'value: "([a-z]+)", label: "([^"]+)"',
                                self._block("export const FOCUS_OPTIONS")))
        assert pairs["academic"] == "学业"
        assert pairs == TAROT_LABEL, pairs

    def test_focus_label_keeps_render_order(self):
        """「换个方向再看」遍历 `Object.keys(FOCUS_LABEL)`，键序就是渲染顺序。"""
        pairs = re.findall(r'(\w+): "([^"]+)"', self._block("export const FOCUS_LABEL"))
        assert [key for key, _ in pairs] == list(FOCUS_ORDER)
        assert dict(pairs)["academic"] == "学业"
