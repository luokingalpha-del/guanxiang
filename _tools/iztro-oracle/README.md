# iztro 金样本（测试期 oracle）

本目录是紫微斗数「外部真值」的产地。**这些 JSON 全部是测试期证据，不进运行时**：
`engine/` 在跑盘时一行都不会读它们，`tests/` 用它们做字段级对齐断言。

## 1. 金样本从哪来

| 项 | 值 |
|---|---|
| oracle 实现 | [iztro](https://github.com/SylarLong/iztro) `2.6.5` |
| 许可证 | MIT（见 `package-lock.json` 的 `"license": "MIT"`） |
| 用法边界 | **仅测试期**：Node 侧一次性生成 JSON，Python 引擎不依赖 Node、不依赖 iztro |
| 版本锁定 | `package.json` 写的是 `^2.6.5`（宽松），**真正的口径是 `package-lock.json` 锁死的 `2.6.5`**，所以重装必须用 `npm ci`，不要用 `npm install` |

「版本口径」说清楚一点：金样本代表的是 **iztro 2.6.5 的行为**，不是「iztro 的最新行为」。
若将来升到 2.7.x 重新生成，差异必须当作一次**代码变更**来审：先看 diff 再改引擎，
不要让 `npm ci` 之外的安装方式悄悄换掉真值来源。

## 2. 文件清单

| 文件（本目录） | 对应 fixture | 生成脚本 | 谁在消费 |
|---|---|---|---|
| `ziwei_golden.json` | `tests/fixtures/ziwei_golden.json` | `gen_golden.mjs` | `tests/test_ziwei_alignment.py` |
| `flow_golden.json` | `tests/fixtures/ziwei_flow_golden.json` | `gen_flow.mjs` | `tests/test_ziwei_flow.py` |
| `year12_golden.json` | `tests/fixtures/ziwei_year12_golden.json` | `gen_year12.mjs` | `tests/test_ziwei_year12.py` |
| `ziwei_table.json` | `tests/fixtures/ziwei_table.json` | `coverage.mjs` | `tests/test_ziwei_rules.py` |
| `shishen12_golden.json` | 无（测试直读本目录，不另存副本） | `gen_shishen12.mjs` | `tests/test_ziwei_shishen12.py` |

另有一份不在本目录：

| 文件 | 对应 fixture | 生成脚本 | 谁在消费 |
|---|---|---|---|
| `_tools/ziwei_liunian_golden_raw.json` | `tests/fixtures/ziwei_liunian_golden.json` | `gen_liunian.cjs` | `tests/test_ziwei_liunian.py` |

`tests/fixtures/` 里的副本与这里的产物**字节一致**（`golden.sha256` 里两行哈希相同即可自证），
入库两份是刻意的：oracle 产物是"出处"，fixture 是测试读取点，两者对不上就说明有人只改了一边。

## 3. 怎么重新生成

前提：Node.js 可用（本机实测 `node -v` = v24.16.0），且能访问 npm 源。
**所有命令都在本目录执行**——`gen_golden.mjs` 和 `coverage.mjs` 用的是相对 CWD 的写出路径，换个目录跑会写到别处。

```powershell
cd D:\DeepSeek\紫薇斗数\_tools\iztro-oracle
npm ci                      # 按 package-lock.json 装 iztro 2.6.5（不要用 npm install）

node gen_golden.mjs         # → ziwei_golden.json     （自报五行局/紫微落宫/时辰索引覆盖）
node gen_flow.mjs           # → flow_golden.json
node gen_year12.mjs         # → year12_golden.json
node gen_shishen12.mjs      # → shishen12_golden.json
node coverage.mjs           # → ziwei_table.json      （同时把覆盖矩阵打到 stdout）
node gen_liunian.cjs        # → _tools/ziwei_liunian_golden_raw.json（见「已知缺口」：绝对路径）
```

再把 oracle 产物同步成测试读取的 fixture 名（**文件名要改，不能只拷目录**）：

```powershell
cd D:\DeepSeek\紫薇斗数\_tools\iztro-oracle
Copy-Item ziwei_golden.json ..\..\tests\fixtures\ziwei_golden.json
Copy-Item flow_golden.json  ..\..\tests\fixtures\ziwei_flow_golden.json
Copy-Item year12_golden.json ..\..\tests\fixtures\ziwei_year12_golden.json
Copy-Item ziwei_table.json  ..\..\tests\fixtures\ziwei_table.json
Copy-Item ..\ziwei_liunian_golden_raw.json ..\..\tests\fixtures\ziwei_liunian_golden.json
```

最后**重算校验清单**（第 4 节），然后跑测试：

```powershell
cd D:\DeepSeek\紫薇斗数
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
.\_tools\python311\python.exe -m pytest tests\test_ziwei_alignment.py tests\test_golden_manifest.py -q --no-header
```

重新生成后若对齐测试**变红**，默认判断是引擎该跟着改，而不是金样本该迁就引擎——
先把差异逐字段读出来（测试的失败信息会点名具体宫位/星曜/四化），再决定动哪边。

## 4. 怎么校验

`golden.sha256` 每行是 `<64 位小写 hex><两个空格><仓库根相对路径>`，与 `sha256sum` 格式兼容：

```
4518519ff22fd563b4828ba6a9bdbf3e91a26633b5a4f48a218e0ac70bd5ba12  tests/fixtures/ziwei_golden.json
```

三种用法：

1. **机器复核（等价于 sha256sum -c）**，在**仓库根目录**执行（清单里的路径相对仓库根）：

   ```powershell
   cd D:\DeepSeek\紫薇斗数
   sha256sum -c _tools\iztro-oracle\golden.sha256     # Git Bash / WSL 下
   # 或纯 PowerShell：
   Get-Content _tools\iztro-oracle\golden.sha256 | ForEach-Object {
     $h, $p = $_ -split '\s+', 2
     $actual = (Get-FileHash $p -Algorithm SHA256).Hash.ToLowerInvariant()
     if ($actual -ne $h) { "MISMATCH $p" } else { "OK $p" }
   }
   ```

2. **测试复核（推荐，CI 里就是这么跑的）**：`tests/test_golden_manifest.py` 断言
   ①清单里每个文件都存在 ②每个文件 sha256 与清单一致 ③清单覆盖了
   **各测试模块从自己的 `GOLDEN_FILES` 常量声明的全部金样本**
   （`test_ziwei_alignment.py` 与 `test_ziwei_shishen12.py`；本文件只把几份并起来，
   不在清单测试里写第二份路径），④本目录下所有 `*.json`（除 npm 的 `package*`）都登记。

3. **重算清单**（合法重新生成之后，工作区干净时执行）：

   ```powershell
   cd D:\DeepSeek\紫薇斗数
   $rels = @(
     '_tools/iztro-oracle/ziwei_golden.json','_tools/iztro-oracle/flow_golden.json',
     '_tools/iztro-oracle/shishen12_golden.json','_tools/iztro-oracle/year12_golden.json',
     '_tools/iztro-oracle/ziwei_table.json','_tools/ziwei_liunian_golden_raw.json',
     'tests/fixtures/ziwei_golden.json','tests/fixtures/ziwei_flow_golden.json',
     'tests/fixtures/ziwei_year12_golden.json','tests/fixtures/ziwei_liunian_golden.json',
     'tests/fixtures/ziwei_table.json'
   ) | Sort-Object
   $lines = foreach ($r in $rels) {
     $h = (Get-FileHash ($r -replace '/','\') -Algorithm SHA256).Hash.ToLowerInvariant()
     "$h  $r"
   }
   [System.IO.File]::WriteAllText(
     'D:\DeepSeek\紫薇斗数\_tools\iztro-oracle\golden.sha256',
     (($lines -join "`n") + "`n"),
     (New-Object System.Text.UTF8Encoding($false)))
   ```

   ⚠️ 重算清单会**掩盖**刚刚发生的改动，所以只在「确认这次改动是有意的」之后做，
   并在提交信息里写明是重新生成（口径：iztro 版本 + 生成脚本）。别拿它灭火。

## 5. 缺文件时的行为（刻意的选择）

- `tests/test_ziwei_alignment.py`：金样本缺失时**显式 skip，并在理由里点名缺哪个文件**
  （`pytest.skip` 走模块级 `pytestmark`），绝不静默通过。改前是模块级 `read_text`
  直接抛 `FileNotFoundError`，表现为整块 collection error，信息里也说不清"缺的是金样本"。
- `tests/test_golden_manifest.py`：**不 skip**。金样本文件丢了/被改了，它就是红的。
  也就是说 skip 只用在"这台机器没有证据"上，"证据被动了"永远是失败。

## 6. 已知缺口（未在本轮解决，别当已修好）

1. **`gen_liunian.cjs` 写死绝对路径**：`fs.writeFileSync('D:/DeepSeek/紫薇斗数/_tools/ziwei_liunian_golden_raw.json', …)`。
   换机器/换盘符会直接失败或写到旧仓库。修法是把该行换成 `new URL('../ziwei_liunian_golden_raw.json', import.meta.url)`
   （其余生成脚本都是这么写的）。本轮只记录、未改，避免擅自改动生成逻辑。
2. ~~**`shishen12_golden.json` 无消费者**~~ **已解决**（`tests/test_ziwei_shishen12.py`）。
   经过核实的原状比上一版记录更糟也更有意思：`_tools/crosscheck_shishen12.py`
   **是存在的**（上一版记录说它不存在，是错的），但它只是个手工脚本、不在 pytest 里，
   跑了也没人看见输出；而 `golden.sha256` 只保证"文件没被悄悄改"，不保证
   "引擎还跟它对得上"。现在两份都留着，分工写清：
   - `tests/test_ziwei_shishen12.py`：pytest 里的正式对齐（2340 个宫位格，
     长生/博士十二神逐宫比对），引擎口径一变就红；
   - `_tools/crosscheck_shishen12.py`：手工探针，可随时本地重跑看逐条差异。
     它用的是 `hour = idx*2`（近似）而不是 `test_ziwei_alignment._hour_from_time_index`
     的正式映射，两者落在同一时辰内所以结果相同；要改口径请改测试那份，别跟着改它。
3. **oracle → fixture 的同步没有脚本**：第 3 节那几条 `Copy-Item` 是手工步骤，
   漏拷一份就会出现「oracle 已重生成、fixture 还是旧的」，此时 `golden.sha256` 里两行哈希不同——
   这是当前唯一的自动告警，靠人看。要彻底消除，得写一个 `sync_fixtures.py` 一并重算清单。
4. **`package.json` 的 `^2.6.5` 仍是宽松区间**：口径靠 `package-lock.json` 兜住。
   若有人 `npm install` 而非 `npm ci`，可能装到 2.6.x 的更高补丁版并重新生成出不同的 JSON。
