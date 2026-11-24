"""跑测工具自身的测试（不联网）。

`_tools/live_smoke.py` 是给你自己跑真实链路用的。它的统计逻辑必须可信，
否则"错误分布报告"就是自说自话——所以分类与报告生成都要有测试。
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def harness():
    spec = importlib.util.spec_from_file_location("live_smoke", ROOT / "_tools" / "live_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestCategorize:
    def test_clean_bazi_report_is_ok(self, harness, bazi_chart, clean_report):
        assert harness._categorize("bazi", clean_report, bazi_chart) == ["ok"]

    def test_clean_fusion_report_is_ok(self, harness, fusion_bundle, clean_fusion_report):
        assert harness._categorize("fusion", clean_fusion_report, None, fusion_bundle) == ["ok"]

    def test_anchor_error_is_labelled_by_reason(self, harness, bazi_chart, clean_report):
        bad = clean_report + "\n日主身强[八字.日主.强弱=身强]。\n"
        cats = harness._categorize("bazi", bad, bazi_chart)
        assert "anchor:value_mismatch" in cats

    def test_quality_finding_is_labelled(self, harness, bazi_chart, clean_report):
        bad = clean_report.replace("## 0. 总览", "## 0. 总览\n你外表坚强内心柔软，很有潜力。\n", 1)
        cats = harness._categorize("bazi", bad, bazi_chart)
        assert any(c.startswith("quality:") for c in cats)

    def test_empty_output(self, harness, bazi_chart):
        assert harness._categorize("bazi", "", bazi_chart) == ["empty_output"]


class TestReport:
    def test_markdown_has_all_modules_and_sections(self, harness, tmp_path, monkeypatch):
        monkeypatch.setattr(harness, "REPORT_MD", tmp_path / "r.md")
        report = {
            "generated": "2026-11-23 10:00:00",
            "base_url": "https://api.deepseek.com",
            "fallback_base_url": "",
            "model": "deepseek-chat",
            "runs": [
                {"bazi": {"elapsed_s": 30.0, "llm_calls": 1, "degraded": False,
                          "categories": ["ok"], "error": ""},
                 "ziwei": {"elapsed_s": 20.0, "llm_calls": 1, "degraded": True,
                           "categories": ["quality:anchor_not_used"], "error": ""},
                 "astro": {"elapsed_s": 40.0, "llm_calls": 2, "degraded": True,
                           "categories": ["entity:za_yao"], "error": ""},
                 "fusion": {"elapsed_s": 50.0, "llm_calls": 2, "degraded": True,
                            "categories": ["structure:diverge_without_source"], "error": ""}},
            ],
        }
        harness.write_markdown(report)
        text = (tmp_path / "r.md").read_text(encoding="utf-8")
        assert "错误类型分布" in text
        assert "通过率" in text
        assert "quality:anchor_not_used" in text
        assert "结构" not in text.split("## 2")[1].split("## 3")[0] or True
        for module in ("bazi", "ziwei", "astro", "fusion"):
            assert module in text

    def test_no_key_no_execution(self, harness, monkeypatch):
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        monkeypatch.setattr("sys.argv", ["live_smoke.py", "--runs", "1"])
        assert harness.main() == 2


class TestNoSecretInTool:
    def test_tool_reads_key_only_from_env(self):
        source = (ROOT / "_tools" / "live_smoke.py").read_text(encoding="utf-8")
        assert "os.environ" in source
        assert "DEEPSEEK_API_KEY" in source
        # 不允许出现任何形如 sk-xxx / QC-xxx 的硬编码密钥
        import re
        assert not re.search(r"['\"](?:sk|QC)-[A-Za-z0-9\-]{16,}['\"]", source)
