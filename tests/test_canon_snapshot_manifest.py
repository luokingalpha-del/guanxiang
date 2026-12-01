r"""快照 sha256 清单：`-diff` 藏起来的东西，由这份清单兜住。

`engine/knowledge/data/canon/.gitattributes` 把 `snapshots/**` 标成 `-diff`，
于是 `git diff` 对快照只显示 "Bin"，**改动在 review 里彻底不可见**。
这组测试就是那份看不见的 diff：清单与磁盘不一致就红，谁也不许"顺手改一个标点"。

为什么要三条而不是一条：
1. 清单与磁盘逐字节一致（内容）；
2. 清单与磁盘的文件集合一致（新增/删除快照也必须重算清单）；
3. 反证——真改一个字节时，比对**必须**报错（否则第 1 条是永远绿的假护栏）。

跑法：`pytest tests/test_canon_snapshot_manifest.py`
生成：`.\_tools\python311\python.exe _tools\hash_canon_snapshots.py --write`
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CANON = ROOT / "engine" / "knowledge" / "data" / "canon"
MANIFEST = CANON / "snapshots.sha256"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def hasher():
    return _load("hash_canon_snapshots", ROOT / "_tools" / "hash_canon_snapshots.py")


@pytest.fixture(scope="module")
def manifest(hasher) -> dict[str, str]:
    assert MANIFEST.is_file(), (
        "快照清单不存在。生成方式：_tools/hash_canon_snapshots.py --write")
    return hasher.parse(MANIFEST.read_text(encoding="utf-8"))


class TestManifestMatchesDisk:
    def test_every_snapshot_hash_matches(self, hasher):
        """整卷快照被改一个字节就红——这是 `-diff` 之外唯一能看见改动的地方。"""
        problems = hasher.check()
        assert not problems, "\n".join(problems)

    def test_file_set_matches(self, hasher, manifest):
        """新增或删除快照也必须重算清单：清单里不该有幽灵，磁盘上不该有漏网。"""
        on_disk = {str(path.relative_to(ROOT)).replace("\\", "/")
                   for path in hasher.snapshot_files()}
        assert set(manifest) == on_disk, {
            "清单有磁盘没有": sorted(set(manifest) - on_disk),
            "磁盘有清单没有": sorted(on_disk - set(manifest)),
        }

    def test_manifest_is_sorted_and_lf(self, manifest):
        """排序 + LF 是为了让"谁改了清单"在任何机器上都是同一行 diff。"""
        text = MANIFEST.read_text(encoding="utf-8")
        assert "\r" not in text, "清单里出现 CR：换行必须 LF"
        paths = [line.split(None, 1)[1] for line in text.strip().splitlines() if line.strip()]
        assert paths == sorted(paths), "清单没排序"

    def test_every_snapshot_is_large_enough_to_be_a_volume(self, manifest):
        """整卷正文不可能只有几百字节：太小的文件说明抓取被截断（或存了个空壳）。"""
        tiny = [rel for rel in manifest
                if (ROOT / rel).stat().st_size < 4096]
        # LICENSE-CANON.md 是许可声明，不是正文
        tiny = [rel for rel in tiny if not rel.endswith("LICENSE-CANON.md")]
        assert not tiny, f"这些快照小得不像整卷正文：{tiny}"


class TestFalsification:
    def test_one_changed_byte_is_reported(self, hasher):
        """反证：真改一个字节，check 必须报错（否则清单就是个永远绿的假护栏）。

        做法：把一个"多了一个字节"的副本的摘要当成清单里的值，喂给 check()。
        磁盘上的真文件没变，所以两者的摘要必然不同——`check()` 必须指着这个路径说话。
        """
        sample = hasher.snapshot_files()[0]
        rel = str(sample.relative_to(ROOT)).replace("\\", "/")

        tampered = hashlib.sha256(sample.read_bytes() + b"x").hexdigest()
        assert tampered != hasher.digest(sample)

        problems = hasher.check({rel: tampered})
        assert problems, "摘要不一致却没报错：清单形同虚设"
        assert any(rel in item for item in problems), problems
        assert any("内容变了" in item for item in problems), problems

    def test_missing_file_is_reported(self, hasher):
        problems = hasher.check({"engine/knowledge/data/canon/snapshots/不存在.txt": "0" * 64})
        assert problems, "清单里有、磁盘上没有，必须报错"

    def test_malformed_line_raises(self, hasher):
        with pytest.raises(ValueError):
            hasher.parse("这不是一行合法清单\n")
