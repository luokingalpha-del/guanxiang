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

# 快照目录 → (单位, 最小字节, 文件数)。单位不同，门槛就不同：
#   「卷」= 整卷正文（三命通會/淵海子平/紫微斗數全書/梅花易數），几千字起，4096 B 是下限；
#   「篇」= 滴天髓 42 篇，一篇原文只有几百字（实测 224–5276 B）；
#   「页」= 明刊本影印按半页转录（n36 一页 2773 B，人工抄的只有这一问答）；
#   「组」= 塔罗 PKT 按花色拼接（每页 200–800 B，单页会撞死门槛，所以按组存，最小 6333 B）。
# 数字都是**实测后钉住**的，不是拍脑袋：加一本书＝加一行，删一行也要改这里。
SNAPSHOT_UNITS: dict[str, tuple[str, int, int]] = {
    "sanming-tonghui": ("卷", 4096, 9),
    "yuanhai-ziping": ("卷", 4096, 1),
    "ziwei-quanshu": ("卷", 4096, 3),
    "meihua-yishu": ("卷", 4096, 3),
    "ditiansui": ("篇", 120, 42),
    "ziwei-mingkan": ("页", 120, 1),
    "waite-pictorial-key": ("组", 4096, 5),
    # Ptolemy《Tetrabiblos》（PG #70850）：按「卷」切四卷（Book I–IV），各 77–133 KB。
    # 单位与整卷一致，不是「篇/页/组」——原书本来就只有四卷。
    "tetrabiblos": ("卷", 4096, 4),
}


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

    def test_every_snapshot_is_large_enough_to_be_its_declared_unit(self, manifest):
        """每个快照目录按自己的**单位**查体量，未登记的目录一律红。

        这条原来是"一律 ≥4096 字节，因为整卷正文不可能只有几百字节"。那句话对**整卷**
        是对的（三命通會 30–106 KB、淵海子平 178 KB、紫微 35–102 KB、梅花 33–48 KB），
        但 P5-2/P5-11 之后快照出现了两种新单位，按卷的门槛会把**正确**的盘判成错的：

        - 滴天髓按「篇」切（42 篇，224–5276 B）——原文一篇本来就只有几百字；
        - 明刊本按「页」转录（n36 一页 2773 B）——一页刻字就这么多。

        所以判据改成"按目录声明单位 + 最小字节 + 文件数"，**三项都要对上**，
        并且**目录必须登记**：`SNAPSHOT_UNITS` 里没有的目录直接红，
        免得新书用"我的单位很小"绕开这条守卫。

        **诚实的局限**：对「篇」「页」这两种小单位，最小字节只能挡空壳与明显截断，
        挡不住"把一篇 3 KB 的原文抓成 1 KB"。那一档由索引侧的
        `quote in snapshot`（引文必须在快照里逐字找到）+ 生成器"先验后写"兜住，
        不在本条的能力范围内。
        """
        on_disk: dict[str, list[Path]] = {}
        for rel in manifest:
            if rel.endswith("LICENSE-CANON.md"):
                continue  # 许可声明不是正文
            parts = Path(rel).parts
            if "snapshots" not in parts:
                continue
            index = parts.index("snapshots")
            if index + 2 > len(parts) - 1:
                continue  # snapshots/ 根下的散文件（清单本身等），不是某本书的快照
            directory = parts[index + 1]
            if len(parts) == index + 2:  # snapshots/<x> 本身是个文件
                continue
            on_disk.setdefault(directory, []).append(ROOT / rel)

        unknown = sorted(set(on_disk) - set(SNAPSHOT_UNITS))
        assert not unknown, (
            f"这些快照目录没在 SNAPSHOT_UNITS 里登记单位与门槛：{unknown}——"
            "新书请加一行（单位, 最小字节, 文件数），否则「太小」这条守卫对它失效")
        problems = []
        for directory, files in sorted(on_disk.items()):
            unit, floor, expected_count = SNAPSHOT_UNITS[directory]
            if len(files) != expected_count:
                problems.append(f"{directory}：{len(files)} 个文件，登记的是 {expected_count} 个{unit}")
            for path in files:
                size = path.stat().st_size
                if size < floor:
                    problems.append(
                        f"{path.relative_to(ROOT)}：{size} B < {floor} B"
                        f"（{directory} 按{unit}存，低于此数更像截断或空壳）")
        assert not problems, problems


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
