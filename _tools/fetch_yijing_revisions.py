"""《周易》64 卦逐卦 revision 抓取器 —— 中文维基文库 MediaWiki API。

## 这个脚本解决什么问题

`engine/gua/data/yijing.json` 的 64 条卦辞/爻辞取自维基文库《周易》逐卦子页
（抓取日 2026-11-30，见该文件 `source[0]` / `source[1]`）。只有 `source_url`
不足以复核：子页标题不变而正文会被编辑，光有 URL 等于「我说我看了那一页」。
`revision`（MediaWiki 页面版本号 `revid`）把「这一卦的卦辞来自**哪一版**页面」
钉死——任何人用 `?oldid=<revid>` 都能重取到一字不差的正文来比对。

## 口径（同时写进 yijing.json 顶层 `source` 新增条目与 `notes`）

* **`revision`** = MediaWiki `revid`，正整数，页面版本号。
* **`retrieved_at`** = **该 revision 的时间戳**（API `rvprop=timestamp` 返回的
  `2024-05-09T09:29:29Z` 这一类），**不是**本次抓取时刻。
  取它的理由：可复核的坐标是「哪一版」而不是「我什么时候查的」。抓取时刻是
  「我做过这件事」的证据，属于本文件（缓存 `fetched_at`）与 yijing.json 顶层
  `source` 的 `fetched` 字段；把两者混成一个字段会让 revision 与 timestamp
  语义脱钩（同一 revision 永远只会有一个 timestamp，但可以被抓取无数次）。
* **`revision` 不是校勘结论**：它是「维基文库这一版的页面」的编号，
  不代表字句正确，也没有与影印本/帛书本对校。见 yijing.json `edition_note`。

## 取哪些页面名

页面名直接从 `engine/gua/data/yijing.json` 的 `hexagrams[].source_url` 还原——
`https://zh.wikisource.org/zh-hans/周易/乾` 剥掉 `/zh-hans/` 语言变体段后就是
**实际请求过的页名**（繁体页名，如 `周易/乾`、`周易/既濟`）。不另抄一份 64 个名字
的表，避免两处真源漂移。`hexagrams[].name_source` 存的是**页面上加粗的卦名渲染**
（zh-hans 变体下为简体，坎作「习坎」），与页名不是一回事，故不以它为准。

## 交叉验证（离线，不需要额外请求）

`_tools/_scratch/pages/NN.html` 是 2026-11-30 抓取落盘的原始 HTML 快照。
MediaWiki 页脚有固定链接 `...&oldid=<revid>`。本脚本从快照里抽出 `oldid`，
与本次 API 返回的 `revid` 逐个比对：

* 一致 → 说明「今天查到的版本 == 当初取正文的那一版」，`revision` 与
  `yijing.json` 里的正文确实对应；
* 不一致或快照缺失 → **不当错误吞掉**，记进 `snapshot_mismatch` / `snapshot_absent`，
  报告里必须点名（说明该页此后被编辑过，现有正文对应的是旧 revision）。

快照目录在 `.gitignore` 里（`_tools/*`），换台机器 clone 后没有该目录，
此时本项检查整体标记为 `skipped`，不影响 revision 本身的有效性。

## 用法

    .\\_tools\\python311\\python.exe _tools\\fetch_yijing_revisions.py            # 抓取 + 落缓存
    .\\_tools\\python311\\python.exe _tools\\fetch_yijing_revisions.py --dry-run  # 只打印页名与分批，不出网
    .\\_tools\\python311\\python.exe _tools\\fetch_yijing_revisions.py --check    # 只校验已有缓存与 yijing.json 是否一致

2026-12-01 实测：本机出口 IP 对 `zh.wikisource.org/w/api.php` 的匿名请求会被
Wikimedia 限速，**默认 1.5s 间隔 + 10s 重试 2 次不够**（首轮 50 标题批次连续 429）。
故脚本把三项参数做成开关，实际抓取用的是更宽的取值（记录在缓存 JSON 与
yijing.json 顶层 `source` 里）：

    .\\_tools\\python311\\python.exe _tools\\fetch_yijing_revisions.py --sleep 5 --retry-sleep 25 --max-retries 6

三条踩过的坑（都不是本脚本的风格选择，写在这里免得下次重犯）：

1. `titles` 里的 `/` **必须原样保留**（`urlencode(..., safe="/|")`）。被编码成
   `%2F` 后 MediaWiki 把 `周易/震` 解析成 `震`，14 个标题全部返回
   `missing=true`——「缺页」是假象。
2. 429 与 5xx 一律按"失败"记账（`failed`），**绝不**降级成 `missing`：
   把限速当成"页面不存在"会让 revision 静默缺失而测试仍绿。
3. 页名取自 `source_url` 时**不能只取最后一段**：path 是 `/zh-hans/周易/乾`，
   `rsplit("/", 1)[-1]` 得到 `乾`。实测 2026-12-01 这样跑，61 个标题报
   `missing=true`，另 3 个（晋/井/鼎）撞上了同名的单字页面、返回了毫无关系的
   revid——**错的 revid 比缺 revid 危险**。故 `page_names()` 断言页名必须以
   `周易/` 开头，对不上就当场退出。

原始 JSON 落 `_tools/_scratch/zhouyi/revisions.json`（gitignore），含每个标题的
`pageid` / `revid` / `timestamp` / `size`、两次请求的 HTTP 码与重试记录、
缺页 / 重定向 / 失败三张清单。该缓存的 sha256 与字节数写进
`yijing.json` 顶层 `source` 新增条目，可离线核对缓存没被改过。

只依赖标准库（`urllib` / `json` / `hashlib`），不加任何运行时依赖。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YIJING_PATH = ROOT / "engine" / "gua" / "data" / "yijing.json"
CACHE_PATH = ROOT / "_tools" / "_scratch" / "zhouyi" / "revisions.json"
SNAPSHOT_DIR = ROOT / "_tools" / "_scratch" / "pages"

API_ENDPOINT = "https://zh.wikisource.org/w/api.php"
USER_AGENT = "guanxiang-research/1.0 (citation verification)"

# MediaWiki 一个 query 最多 50 个 titles；64 卦 → 2 次请求。
BATCH_SIZE = 50
SLEEP_BETWEEN_REQUESTS = 1.5   # 两次请求之间的强制间隔（秒）
RETRY_SLEEP = 10.0             # 429 / 5xx 后等待（秒）
MAX_RETRIES = 2                # 429 / 5xx 最多重试次数（不含首次）
REQUEST_TIMEOUT = 60

# 快照页脚的固定链接：...&amp;oldid=2404991（HTML 里 `&` 实体成 `&amp;`，故前面不锚 `[?&]`）
OLDID_RE = re.compile(r"oldid=(\d+)")


class FetchFailed(RuntimeError):
    """某个批次最终失败（429/5xx/网络）。**绝不能**被当成「页面不存在」。"""


# ───────────────────────────── 页名 / 工具 ─────────────────────────────


EXPECTED_PREFIX = "周易/"


def _page_name_from_url(url: str) -> str:
    """`https://zh.wikisource.org/zh-hans/周易/乾` → `周易/乾`。

    注意 path 是 `/zh-hans/周易/乾`：**语言变体段必须剥掉、页名本身含一个 `/`**。
    只取最后一段（`rsplit("/", 1)[-1]`）会得到 `乾`，API 会当成另一个页面
    （实测 2026-12-01：64 个标题全部 `missing=true`，另有 3 个撞到了同名的
    单字页面而返回了毫不相干的 revid）——这类错必须当场炸，不能静默降级。
    """
    parts = [part for part in urllib.parse.urlsplit(url).path.split("/") if part]
    if parts and (parts[0] == "wiki" or parts[0].startswith("zh")):
        parts = parts[1:]
    if not parts:
        raise SystemExit(f"source_url 取不出页名：{url!r}")
    return urllib.parse.unquote("/".join(parts))


def page_names() -> list[str]:
    """从 yijing.json 的 source_url 还原 64 个页面名（顺序即卦序）。"""
    payload = json.loads(YIJING_PATH.read_text(encoding="utf-8"))
    names: list[str] = []
    for item in payload["hexagrams"]:
        name = _page_name_from_url(item.get("source_url") or "")
        if not name.startswith(EXPECTED_PREFIX):
            raise SystemExit(
                f"hexagrams[{item.get('number')}] 的页名 {name!r} 不以 {EXPECTED_PREFIX!r} 开头；"
                "拒绝用错页名去查 revision")
        names.append(name)
    return names


def build_url(titles: list[str]) -> str:
    params = {
        "action": "query",
        "prop": "revisions",
        "rvprop": "ids|timestamp|size",
        "rvslots": "main",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": "|".join(titles),
    }
    # safe="/|" 是必须的，不是风格选择：页名里的 `/` 若被编码成 `%2F`，
    # MediaWiki 会把 `周易/震` 解析成 `震`（实测 2026-12-01：14 个标题全被
    # 报成 missing=true，返回的 title 掉了 `周易/` 前缀），于是"缺页"是假的。
    return API_ENDPOINT + "?" + urllib.parse.urlencode(params, safe="/|")


def fetch_once(url: str, proxy: str | None) -> tuple[int, str]:
    """单次 HTTP GET，返回 (status, body)。HTTPError 也把 body 带回来便于诊断。"""
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else []
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with opener.open(req, timeout=REQUEST_TIMEOUT) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:            # 4xx / 5xx
        return exc.code, exc.read().decode("utf-8", "replace")


def fetch_with_retry(url: str, proxy: str | None, retry_sleep: float, max_retries: int) -> tuple[int, str, dict]:
    """429 / 5xx / 网络错误 → sleep retry_sleep 后重试，最多 max_retries 次。

    返回 (status, body, attempt_log)；最终失败抛 FetchFailed，由调用方把这批标题
    记成 `failed`（**不是** `missing`）。
    """
    log: dict = {"attempts": 0, "retries": 0, "waits_s": [], "final_status": None,
                 "final_error": None}
    last_status, last_body = None, ""
    for attempt in range(max_retries + 1):
        log["attempts"] += 1
        if attempt:
            log["retries"] += 1
            log["waits_s"].append(retry_sleep)
            time.sleep(retry_sleep)
        try:
            status, body = fetch_once(url, proxy)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_status, last_body = None, ""
            log["final_error"] = f"{type(exc).__name__}: {exc}"
            continue
        last_status, last_body = status, body
        if status == 200:
            log["final_status"] = 200
            return status, body, log
        # 429（限速）与 5xx（服务端）视为可重试；其余 4xx 立即失败
        if status == 429 or 500 <= status < 600:
            log["final_error"] = f"HTTP {status}"
            continue
        log["final_status"] = status
        log["final_error"] = f"HTTP {status}"
        break
    log["final_status"] = last_status
    raise FetchFailed(json.dumps({"log": log, "body_head": last_body[:300]}, ensure_ascii=False))


# ───────────────────────────── 解析 API 响应 ─────────────────────────────


def parse_batch(payload: dict, requested: list[str]) -> dict:
    """把一批响应拆成 records / missing / redirects / normalized。

    formatversion=2 下：`query.pages[]` 里每页有 `pageid` + `revisions[0]`；
    不存在的页只有 `missing: true`（无 pageid，也无 revisions）。
    """
    query = payload.get("query") or {}
    normalizations = {row["from"]: row["to"] for row in query.get("normalized") or []}
    redirects = {row["from"]: row["to"] for row in query.get("redirects") or []}
    by_title = {page.get("title"): page for page in query.get("pages") or []}

    records, missing, missing_titles = [], [], []
    redirect_rows = []
    for title in requested:
        resolved = redirects.get(normalizations.get(title, title), normalizations.get(title, title))
        page = by_title.get(resolved)
        if page is None:
            missing.append({"requested": title, "reason": "响应里没有这个标题（既非缺页也非重定向）"})
            missing_titles.append(title)
            continue
        if page.get("missing"):
            missing.append({"requested": title, "reason": "MediaWiki 返回 missing=true（页面不存在）"})
            missing_titles.append(title)
            continue
        revisions = page.get("revisions") or []
        if not revisions:
            missing.append({"requested": title, "reason": "页面存在但 revisions 为空"})
            missing_titles.append(title)
            continue
        latest = revisions[0]
        if title != resolved:
            redirect_rows.append({"requested": title, "resolved": resolved})
        records.append({
            "requested": title,
            "title": resolved,
            "pageid": page.get("pageid"),
            "revid": latest.get("revid"),
            "parentid": latest.get("parentid"),
            "timestamp": latest.get("timestamp"),
            "size": latest.get("size"),
        })
    return {"records": records, "missing": missing, "missing_titles": missing_titles,
            "redirects": redirect_rows}


# ─────────────────────── 快照 oldid 交叉验证（离线） ───────────────────────


def snapshot_oldids() -> dict[int, int]:
    """从 `_tools/_scratch/pages/NN.html` 抽出 `oldid`，键为卦序（1 起）。"""
    out: dict[int, int] = {}
    if not SNAPSHOT_DIR.is_dir():
        return out
    for path in sorted(SNAPSHOT_DIR.glob("*.html")):
        stem = path.stem.split("_")[0]
        if not stem.isdigit():
            continue
        number = int(stem)
        if number in out:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        match = OLDID_RE.search(text)
        if match:
            out[number] = int(match.group(1))
    return out


def crosscheck_snapshots(records: list[dict]) -> dict:
    snapshots = snapshot_oldids()
    if not SNAPSHOT_DIR.is_dir():
        return {"status": "skipped",
                "reason": f"没有 {SNAPSHOT_DIR.name} 快照目录（.gitignore 下，换机器 clone 后不存在）",
                "matched": 0, "mismatched": [], "absent": []}
    if not snapshots:
        return {"status": "unavailable", "reason": "快照目录存在但没抽到任何 oldid",
                "matched": 0, "mismatched": [], "absent": []}
    matched, mismatched, absent = 0, [], []
    for row in sorted(records, key=lambda item: item["number"] or 0):
        oldid = snapshots.get(row["number"])
        if oldid is None:
            absent.append({"number": row["number"], "name": row["name"]})
        elif oldid != row["revid"]:
            mismatched.append({"number": row["number"], "name": row["name"],
                               "snapshot_oldid": oldid, "api_revid": row["revid"]})
        else:
            matched += 1
            row["snapshot_oldid"] = oldid
    status = "ok" if not mismatched and not absent else "partial"
    return {"status": status, "snapshot_dir": str(SNAPSHOT_DIR.relative_to(ROOT)),
            "matched": matched, "mismatched": mismatched, "absent": absent}


# ───────────────────────────── 主流程 ─────────────────────────────


def run(proxy: str | None, sleep_between: float, retry_sleep: float, max_retries: int) -> dict:
    names = page_names()
    started = datetime.now(timezone.utc)
    batches = [names[i:i + BATCH_SIZE] for i in range(0, len(names), BATCH_SIZE)]

    records: list[dict] = []
    missing, redirects, requests_log, failed = [], [], [], []
    for index, batch in enumerate(batches, start=1):
        if index > 1:
            time.sleep(sleep_between)
        url = build_url(batch)
        entry = {"batch": index, "titles": len(batch), "url": url}
        try:
            status, body, log = fetch_with_retry(url, proxy, retry_sleep, max_retries)
        except FetchFailed as exc:
            payload = json.loads(str(exc))
            entry.update({"http_status": payload["log"]["final_status"],
                          "attempts": payload["log"]["attempts"],
                          "retries": payload["log"]["retries"],
                          "waits_s": payload["log"]["waits_s"],
                          "failed": True,
                          "error": payload["log"]["final_error"],
                          "body_head": payload["body_head"]})
            requests_log.append(entry)
            for title in batch:
                failed.append({"requested": title, "reason": f"批次 {index} 抓取失败："
                                                             f"{payload['log']['final_error']}"})
            continue
        entry.update({"http_status": status, "attempts": log["attempts"], "retries": log["retries"],
                      "waits_s": log["waits_s"]})
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            entry.update({"failed": True, "error": f"响应不是 JSON：{exc}", "body_head": body[:300]})
            requests_log.append(entry)
            for title in batch:
                failed.append({"requested": title, "reason": f"批次 {index} 响应不是 JSON"})
            continue
        entry["pages_returned"] = len((payload.get("query") or {}).get("pages") or [])
        entry["batchcomplete"] = bool(payload.get("batchcomplete"))
        entry["continued"] = "continue" in payload
        if "continue" in payload:
            entry["continue_token"] = payload["continue"]
        requests_log.append(entry)
        parsed = parse_batch(payload, batch)
        records.extend(parsed["records"])
        missing.extend(parsed["missing"])
        redirects.extend(parsed["redirects"])

    # 把卦序与卦名挂回每条记录（raw 里只有页名）
    by_page = {}
    yijing = json.loads(YIJING_PATH.read_text(encoding="utf-8"))
    for item in yijing["hexagrams"]:
        by_page[_page_name_from_url(item["source_url"])] = (item["number"], item["name"])
    for row in records:
        number, name = by_page.get(row["requested"], (None, None))
        row["number"] = number
        row["name"] = name
    records.sort(key=lambda item: (item["number"] is None, item["number"] or 0))

    envelope = {
        "what": "《周易》64 卦逐卦子页的 MediaWiki revision（revid/timestamp/size），yijing.json 的来源定位",
        "api": API_ENDPOINT,
        "api_query": "action=query&prop=revisions&rvprop=ids|timestamp|size&rvslots=main"
                     "&format=json&formatversion=2&redirects=1",
        "api_url_example": build_url(names[:1]),
        "user_agent": USER_AGENT,
        "page_names_from": "engine/gua/data/yijing.json :: hexagrams[].source_url 的 path 剥掉语言变体段"
                           "（zh-hans）后的完整页名，percent-decode，如 周易/乾、周易/既濟；"
                           "不经 name_source（那是页面上加粗卦名的简体渲染，坎作「习坎」）",
        "page_names": names,
        "batch_size": BATCH_SIZE,
        "sleep_between_requests_s": sleep_between,
        "retry_policy": {"on": "429/5xx/网络错误", "sleep_s": retry_sleep, "max_retries": max_retries},
        "proxy": proxy or "未使用（直连；本机 TUN/系统代理对 urllib 透明）",
        "fetched_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "requests": requests_log,
        "page_count": len(records),
        "pages": records,
        "redirects": redirects,
        "missing": missing,
        "failed": failed,
    }
    envelope["snapshot_crosscheck"] = crosscheck_snapshots(records)
    return envelope


def write_cache(envelope: dict) -> dict:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(envelope, ensure_ascii=False, indent=1) + "\n"
    CACHE_PATH.write_text(text, encoding="utf-8", newline="\n")
    raw = CACHE_PATH.read_bytes()
    return {"path": str(CACHE_PATH), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def reload_cache() -> dict:
    if not CACHE_PATH.exists():
        raise SystemExit(f"缓存不存在：{CACHE_PATH}（先跑一次不带 --check 的抓取）")
    return json.loads(CACHE_PATH.read_text(encoding="utf-8"))


def summarize(envelope: dict, cache_meta: dict | None) -> None:
    print("=" * 72)
    print("《周易》64 卦 revision 抓取")
    print("=" * 72)
    print(f"页面名来源：{envelope['page_names_from']}")
    print(f"目标页数：{len(envelope['page_names'])}  分批：{len(envelope['requests'])} 次请求")
    for entry in envelope["requests"]:
        print(f"  批次 {entry['batch']}: HTTP {entry['http_status']}  "
              f"titles={entry['titles']}  返回页={entry.get('pages_returned')}  "
              f"尝试={entry.get('attempts')} 重试={entry.get('retries')} "
              f"等待={entry.get('waits_s')}"
              + (f"  失败：{entry.get('error')}" if entry.get("failed") else ""))
    print(f"取到 revision：{envelope['page_count']} / {len(envelope['page_names'])}")
    revids = [row["revid"] for row in envelope["pages"] if isinstance(row.get("revid"), int)]
    if revids:
        print(f"distinct revid：{len(set(revids))}  最小 {min(revids)}  最大 {max(revids)}")
        stamps = sorted(row["timestamp"] for row in envelope["pages"] if row.get("timestamp"))
        if stamps:
            print(f"retrieved_at 范围：{stamps[0]} … {stamps[-1]}")
    for label in ("missing", "failed"):
        if envelope[label]:
            print(f"  !! {label}：")
            for row in envelope[label]:
                print(f"     - {row}")
    if envelope["redirects"]:
        print("  !! 重定向：")
        for row in envelope["redirects"]:
            print(f"     - {row['requested']} → {row['resolved']}")
    check = envelope["snapshot_crosscheck"]
    if check["status"] in ("skipped", "unavailable"):
        print(f"快照 oldid 交叉验证：{check['status']}（{check['reason']}）")
    else:
        print(f"快照 oldid 交叉验证：{check['status']}（一致 {check['matched']}）")
    for row in check.get("mismatched") or []:
        print(f"  !! oldid 不一致：{row['name']} 快照 {row['snapshot_oldid']} ≠ API {row['api_revid']}")
    for row in check.get("absent") or []:
        print(f"  !! 快照缺失：第 {row['number']} 卦 {row['name']}")
    if cache_meta:
        print(f"缓存：{cache_meta['path']}")
        print(f"      字节 {cache_meta['bytes']}  sha256 {cache_meta['sha256']}")


def check_cache() -> int:
    cached = reload_cache()
    yijing = json.loads(YIJING_PATH.read_text(encoding="utf-8"))
    by_number = {row["number"]: row for row in cached["pages"]}
    problems = []
    for item in yijing["hexagrams"]:
        row = by_number.get(item["number"])
        if row is None:
            problems.append(f"第 {item['number']} 卦 {item['name']}：缓存里没有")
            continue
        if item.get("revision") != row["revid"]:
            problems.append(f"第 {item['number']} 卦 {item['name']}：json.revision={item.get('revision')} ≠ 缓存 revid={row['revid']}")
        if item.get("retrieved_at") != row["timestamp"]:
            problems.append(f"第 {item['number']} 卦 {item['name']}：json.retrieved_at={item.get('retrieved_at')} ≠ 缓存 timestamp={row['timestamp']}")
    raw = CACHE_PATH.read_bytes()
    print(f"缓存 sha256={hashlib.sha256(raw).hexdigest()} bytes={len(raw)}")
    if problems:
        print(f"不一致 {len(problems)} 处：")
        for line in problems:
            print("  -", line)
        return 1
    print(f"OK：yijing.json 64 卦的 revision / retrieved_at 与缓存逐条一致")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="《周易》64 卦逐卦 revision 抓取（中文维基文库 MediaWiki API）")
    parser.add_argument("--dry-run", action="store_true", help="只打印页名与分批，不出网")
    parser.add_argument("--check", action="store_true", help="只校验已有缓存与 yijing.json 是否一致")
    parser.add_argument("--proxy", default=None, help="HTTP(S) 代理，如 http://127.0.0.1:7897；默认直连")
    parser.add_argument("--sleep", type=float, default=SLEEP_BETWEEN_REQUESTS,
                        help=f"两次请求之间的间隔秒数（默认 {SLEEP_BETWEEN_REQUESTS}）")
    parser.add_argument("--retry-sleep", type=float, default=RETRY_SLEEP,
                        help=f"429/5xx 后的等待秒数（默认 {RETRY_SLEEP}）")
    parser.add_argument("--max-retries", type=int, default=MAX_RETRIES,
                        help=f"429/5xx 最多重试次数（默认 {MAX_RETRIES}）")
    args = parser.parse_args(argv)

    if args.check:
        return check_cache()

    if args.dry_run:
        names = page_names()
        print(f"页名 {len(names)} 个，{BATCH_SIZE} 个一批 → {(len(names) + BATCH_SIZE - 1) // BATCH_SIZE} 次请求")
        for index, name in enumerate(names, start=1):
            print(f"  {index:2d} {name}")
        print("批次 1 URL：", build_url(names[:BATCH_SIZE]))
        return 0

    envelope = run(args.proxy, args.sleep, args.retry_sleep, args.max_retries)
    if envelope["failed"]:
        summarize(envelope, None)
        print("\n有批次最终失败——不写缓存、不改 yijing.json。请稍后重跑（可能是 Wikimedia 限速）。")
        return 2
    if envelope["missing"]:
        summarize(envelope, None)
        print("\n有缺页——不写缓存。请先确认页名（缺页不等于 bug，但必须先查清楚）。")
        return 3
    cache_meta = write_cache(envelope)
    summarize(envelope, cache_meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
