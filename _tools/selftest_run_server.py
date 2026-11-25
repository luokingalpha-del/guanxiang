"""自检 run_server.py 的 .env 读取：不打印密钥、不覆盖已有环境变量。

这段逻辑直接决定"密钥有没有进进程"，而它出错的表现是**静默退回回放**——
看起来能跑，其实一句真模型都没调。所以单独测。
"""

import importlib.util
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")

spec = importlib.util.spec_from_file_location("rs", "_tools/run_server.py")
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)

tmp = Path(tempfile.gettempdir()) / "dsh_env_selftest.env"
tmp.write_text(
    "# 注释不算\n"
    "DEEPSEEK_API_KEY=sk-selftest-not-a-real-key\n"
    "DEEPSEEK_MODEL=\"deepseek-flash\"\n"
    "空白行下面那条也不要吞\n"
    "\n"
    "GUANXIANG_X='带引号'\n",
    encoding="utf-8",
)

os.environ.pop("DEEPSEEK_API_KEY", None)
os.environ["DEEPSEEK_MODEL"] = "already-set"          # 已存在的不得被覆盖

loaded = rs.load_env(tmp)
names = [k for k, _, _ in loaded]
print("解析到的键：", names)
assert names == ["DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "GUANXIANG_X"], names

assert os.environ["DEEPSEEK_API_KEY"].startswith("sk-selftest"), "没写进环境"
assert os.environ["DEEPSEEK_MODEL"] == "already-set", "覆盖了已有变量"
assert os.environ["GUANXIANG_X"] == "带引号", os.environ["GUANXIANG_X"]

flags = {k: created for k, created, _ in loaded}
assert flags["DEEPSEEK_API_KEY"] is True
assert flags["DEEPSEEK_MODEL"] is False

# 安全：describe 的输出里不能出现密钥前缀
import io
from contextlib import redirect_stdout

buf = io.StringIO()
with redirect_stdout(buf):
    rs.describe(loaded)
out = buf.getvalue()
print(out)
assert "sk-selftest" not in out, "打印出了密钥！"
assert "长度" in out

tmp.unlink()
print("run_server 自检通过")