#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""爬取「双机内存 / 映像隐藏 / 逆向」方向的 MCP 服务与 Agent 技能仓。"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_k, None)

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN = os.environ.get("GH_TOKEN", "")
UA = "skillx-crawler/1.0"

MCP_QUERIES = [
    "mcp reverse engineering",
    "mcp binary analysis",
    "mcp memory forensics",
    "mcp malware analysis",
    "mcp disassembler",
    "modelcontextprotocol security",
    "mcp process memory",
]

SKILL_QUERIES = [
    "claude skill reverse engineering",
    "agent skills malware analysis",
    "codex skill reverse",
    "claude code skills security",
    "agent skill memory forensics",
    "skills dma memory",
    "claude skill binary",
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


def search(q, min_stars):
    url = ("https://api.github.com/search/repositories?q=%s&sort=stars&order=desc&per_page=15"
           % urllib.parse.quote("%s stars:>=%d" % (q, min_stars)))
    st, j = gh(url)
    if st != 200:
        print("  ! %-44s HTTP %s" % (q, st))
        return []
    items = j.get("items", [])
    print("  %-46s %d 条" % (q, len(items)))
    return items


def main():
    seen = OrderedDict()
    print("MCP 搜索 …")
    for q in MCP_QUERIES:
        for it in search(q, 50):
            if it.get("archived"):
                continue
            fn = it.get("full_name")
            rec = seen.setdefault(fn, {
                "kind": "mcp", "full_name": fn,
                "description": (it.get("description") or "")[:200],
                "stars": it.get("stargazers_count"),
                "license": ((it.get("license") or {}).get("spdx_id") or ""),
                "pushed_at": (it.get("pushed_at") or "")[:10],
                "topics": (it.get("topics") or [])[:10],
                "html_url": it.get("html_url"),
            })
        time.sleep(2.2)

    print("\n技能仓搜索 …")
    for q in SKILL_QUERIES:
        for it in search(q, 30):
            if it.get("archived"):
                continue
            fn = it.get("full_name")
            if fn in seen:
                continue
            seen[fn] = {
                "kind": "skills", "full_name": fn,
                "description": (it.get("description") or "")[:200],
                "stars": it.get("stargazers_count"),
                "license": ((it.get("license") or {}).get("spdx_id") or ""),
                "pushed_at": (it.get("pushed_at") or "")[:10],
                "topics": (it.get("topics") or [])[:10],
                "html_url": it.get("html_url"),
            }
        time.sleep(2.2)

    rows = sorted(seen.values(), key=lambda r: -(r.get("stars") or 0))
    od = os.path.join(ROOT, "scripts", "upstream-audit")
    os.makedirs(od, exist_ok=True)
    p = os.path.join(od, "memory-skills-mcp.json")
    json.dump({"generatedAt": time.strftime("%Y-%m-%d"), "count": len(rows), "candidates": rows},
              open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n候选 %d 个 -> %s" % (len(rows), p))
    for r in rows[:35]:
        print("  %-8s %-42s ★%-6d %-12s %s" % (
            r["kind"], r["full_name"][:42], r["stars"] or 0, r["license"] or "-", (r["description"] or "")[:44]))


if __name__ == "__main__":
    main()
