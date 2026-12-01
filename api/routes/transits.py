"""行运位置层：`POST /api/astro/transits`。

## 这条端点为什么存在

`engine/astro/transits.py` 早就算完了（五颗慢行星的位置 / 与本命点的相位 / 落本命第几宫），
但能力账本里它 `surfaces=()`——"没有界面就不许假装有"。这一层加上界面之后，
读者才第一次能看见这份结果；本文件只做三件事：把出生信息变成一张本命盘、
把时刻交给引擎、把引擎的返回值**原样**交出去。

## 为什么不重算、不裁剪、不改名

路由层如果对结果做任何加工（四舍五入、删警告、把 targets 改名 points），
「界面显示的数字」与「证据链上的数字」就会是两份东西。测试
（`tests/test_transits_api.py`）直接拿 `transits()` 的输出比整份响应，
加工过的字段会当场红。

## 为什么不拆成"行星表 / 相位表"两个端点

三张表必须是**同一个时刻的同一次截面**：分开取，两次请求之间慢行星还在动，
界面上"木星落第 10 宫"与相位表里木星的黄经就可能不是同一瞬间算的。
这类不一致肉眼看不出来，也无法用截图发现。

## 缺省 `when` 为什么不用字符串

"此刻"是一个绝对时刻。若把它写成 `"YYYY-MM-DD HH:MM"` 字符串，引擎只能按
出生地的历史时区规则去猜偏移——本命盘 `input` 里没有 IANA 时区名（只有地名 +
偏移分钟），于是每一次"看现在"都会附带那条「若该地实行夏令时可能差 1 小时」的
退化警告，而这在"现在"这个场景里是**假警报**：现在几点钟，服务器的时区数据库知道。
所以缺省时直接给引擎一个带 tzinfo 的当前时刻（`tz_source="embedded"`），
偏移精确；用户显式写了 `when`（当地民用时的字符串）时，才回到"推断偏移 + 声明不确定性"
那条路，`tz_offset_minutes` 也只在**这条路上**有意义——它解释的是那串钟表时间。
两条路的差别在响应的 `when.tz_source` 里看得见（`embedded` / `explicit` / `iana` / `natal`）。
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException

from api.deps import get_engines
from api.schemas import TransitsIn, TransitsOut
from engine.astro.transits import transits
from engine.orchestrator.slots import Slots

router = APIRouter(tags=["transits"])

# 与 `api/routes/chart.py::FIELDS` 同一份：出生信息只有一套字段，
# 两处不一致会让同一份输入在 `/api/chart` 与这里排出两张盘。
FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
          "birthplace", "calendar_type", "is_leap_month")


def _now() -> datetime:
    """此刻，带时区（服务器本机偏移）。

    为什么不在缺省 `when` 时套用请求里的 `tz_offset_minutes`：那个字段的语义是
    "用来解释你写的那串钟表时间是哪个偏移"（本命盘只给得出地名和偏移分钟，
    引擎要靠它把民用时换成 UT）。有没有 `when` 决定它有没有意义——**"现在"没有
    钟表时间要解释**，此刻的偏移由系统时区数据库给，不需要谁来猜。
    实际用了哪个偏移、来自哪里，响应里的 `when.tz_offset_minutes / tz_source` 写着。
    """
    return datetime.now().astimezone()


@router.post("/astro/transits", response_model=TransitsOut)
def build_transits(req: TransitsIn) -> TransitsOut:
    slots = Slots(**{k: v for k, v in req.slots.items() if k in FIELDS})
    if not slots.birth_date or not slots.gender:
        raise HTTPException(status_code=422,
                            detail="缺出生日期或性别；行运要挂在一张本命盘上，不做猜测")

    # 星盘缺经纬度 / 时辰未知（L2·L3）由引擎自己抛 ChartInputError，
    # 再由 api/main.py 的处理器统一转成契约形状（code/field/retryable/message/hint）。
    # 这里不 try/except，也不预检：同一条规则两处实现就会有两种说法。
    natal = get_engines().build("astro", slots)

    when = (req.when or "").strip()
    if when:
        # 给了钟表时间：把它连同偏移交给引擎去做 UT 换算（偏移留空时引擎按 IANA
        # 历史规则推断，推不出来才退回本命盘的固定偏移并写警告）。
        result = transits(natal, when, tz_offset_minutes=req.tz_offset_minutes)
    else:
        # 没给：用带时区的当前时刻（理由见 _now 与模块 docstring 末段）。
        result = transits(natal, _now())
    return TransitsOut(**result)
