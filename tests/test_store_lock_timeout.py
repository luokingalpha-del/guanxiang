"""写锁超时：卡住的语句不许把整站拖死。

这一组守的是 P3 实测到的一次真事故：服务跑一段时间后，`POST /api/session` 与
`POST /api/reading`（开流前先建会话）双双零字节挂死，`/api/health`、`/api/chart`
（不碰库）照常 200，重启进程立刻恢复——症状是"页面一直转圈、日志什么都没有"。
根因形态是"一把写锁 + 默认无限等待"：只要有一条语句卡住，锁就再也不释放。

断言的不是"锁会不会卡"，而是**卡住之后调用方多久能拿到错误**：
宁可一次请求失败并留下 code，也不要整站静默停摆。
"""

from __future__ import annotations

import threading
import time

import pytest

from api.store import Store, StoreTimeout


@pytest.fixture()
def store():
    item = Store(":memory:")
    yield item
    item.close() if hasattr(item, "close") else None


def test_lock_timeout_is_bounded_and_short(store):
    """上限必须是有限值，且短到能当"出事了"的信号用。"""
    assert 0 < store.LOCK_TIMEOUT_S <= 30
    assert 0 < store.BUSY_TIMEOUT_MS <= 30_000


def test_hung_writer_makes_the_next_writer_fail_instead_of_hanging(store, monkeypatch):
    """有人占着锁不放：第二个写入方必须在超时后抛 StoreTimeout，而不是永远等。"""
    monkeypatch.setattr(Store, "LOCK_TIMEOUT_S", 0.2)
    release = threading.Event()

    def hog():
        # 直接占锁不放，模拟"某条语句卡住了"这件事本身
        store._lock.acquire()
        release.wait(5)
        store._lock.release()

    thread = threading.Thread(target=hog, daemon=True)
    thread.start()
    time.sleep(0.05)

    started = time.monotonic()
    with pytest.raises(StoreTimeout) as excinfo:
        store.create_session(client="probe")
    elapsed = time.monotonic() - started

    release.set()
    thread.join(timeout=5)

    assert elapsed < 2, f"等了 {elapsed:.2f} 秒才失败——超时没生效"
    # 错误信息要能指到库，否则日志里只有一句"超时"没有线索
    assert ":memory:" in str(excinfo.value)


def test_normal_write_is_not_slowed_down(store):
    """加了闸之后，正常写入必须还是毫秒级（别把超时做成常态等待）。"""
    started = time.monotonic()
    session = store.create_session(client="probe")
    store.save_session(session)
    assert time.monotonic() - started < 1


def test_lock_is_released_after_a_failed_statement(store):
    """语句自己报错也不能把锁留下——留下就是下一次挂死的开始。"""
    with pytest.raises(Exception):
        with store._write():
            raise RuntimeError("模拟语句中途出错")
    # 锁已释放：下一次写能立刻成功
    store.create_session(client="after-error")


def test_busy_timeout_reaches_sqlite(store):
    """`PRAGMA busy_timeout` 真的设进去了（不是只写在常量里好看）。"""
    value = store._conn.execute("PRAGMA busy_timeout").fetchone()[0]
    assert value == Store.BUSY_TIMEOUT_MS
