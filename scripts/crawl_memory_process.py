#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""爬取「双机内存读写 / 隐藏进程 / 擦除映像 PE 头 / 手动映射」方向项目。

产出 scripts/upstream-audit/memory-process-raw.json(候选池,待筛选收录)。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, OrderedDict

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_k, None)

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN = os.environ.get("GH_TOKEN", "")
UA = "skillx-crawler/1.0"
MIN_STARS = 100
PUSHED_SINCE = "2023-01-01"

QUERIES = [
    "dma memory read write",
    "pcileech",
    "memprocfs",
    "fpga dma",
    "process hiding windows",
    "hide process driver",
    "pe header erase",
    "wipe pe header",
    "manual map dll",
    "manual mapping",
    "image header hiding",
    "memory scanner evasion",
    "kernel driver read write memory",
    "hypervisor memory introspection",
    "ept hook",
    "anti cheat bypass memory",
    "游戏内存读写",
    "内存隐藏 进程",
]


def gh(url):
    h = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request(url, headers=h)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 502, 503):
                time.sleep(6 * (attempt + 1))
                continue
            return e.code, {}
        except Exception:  # noqa: BLE001
            time.sleep(4)
    return 0, {}


def search(q):
    url = ("https://api.github.com/search/repositories?q=%s&sort=stars&order=desc&per_page=20"
           % urllib.parse.quote("%s stars:>=%d pushed:>=%s" % (q, MIN_STARS, PUSHED_SINCE)))
    st, j = gh(url)
    if st != 200:
        print("  ! %-44s HTTP %s" % (q, st))
        return []
    items = j.get("items", [])
    print("  %-46s %d 条" % (q, len(items)))
    return items


def main():
    seen = OrderedDict()
    print("搜索 %d 组关键词 …\n" % len(QUERIES))
    for q in QUERIES:
        for it in search(q):
            fn = it.get("full_name")
            if not fn or it.get("archived"):
                continue
            seen.setdefault(fn, {
                "full_name": fn,
                "description": (it.get("description") or "")[:200],
                "stars": it.get("stargazers_count"),
                "language": it.get("language"),
                "license": ((it.get("license") or {}).get("spdx_id") or ""),
                "pushed_at": (it.get("pushed_at") or "")[:10],
                "topics": (it.get("topics") or [])[:12],
                "html_url": it.get("html_url"),
            })
        time.sleep(2.2)

    rows = sorted(seen.values(), key=lambda r: -(r.get("stars") or 0))
    od = os.path.join(ROOT, "scripts", "upstream-audit")
    os.makedirs(od, exist_ok=True)
    p = os.path.join(od, "memory-process-raw.json")
    json.dump({"generatedAt": time.strftime("%Y-%m-%d"), "count": len(rows), "candidates": rows},
              open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n候选 %d 个 -> %s" % (len(rows), p))
    for r in rows[:40]:
        print("  %-44s ★%-7d %-12s %s" % (
            r["full_name"][:44], r["stars"] or 0, r["license"] or "-", (r["description"] or "")[:50]))


if __name__ == "__main__":
    main()
