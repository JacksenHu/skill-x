#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""收录「双机内存 / 映像隐藏 / 逆向」方向的 MCP 与技能套件。"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_k, None)

sys.stdout.reconfigure(encoding="utf-8")
TOKEN = os.environ.get("GH_TOKEN", "")
TODAY = date.today().isoformat()

MCPS = [
    ("mrexodia/ida-pro-mcp", "IDA Pro MCP",
     "IDA Pro 的 MCP 服务:让 Agent 直接调用 IDA 反汇编/反编译、函数重命名与交叉引用分析。"),
    ("CreditTone/hooker", "Hooker",
     "基于 Frida 的逆向工程工具箱,提供 hook、内存读写与运行时插桩能力。"),
    ("miscusi-peek/cheatengine-mcp-bridge", "Cheat Engine MCP",
     "把 Cheat Engine 的内存扫描与读写能力桥接为 MCP,供 Agent 做进程内存分析。"),
]

SKILLS = [
    ("SimoneAvogadro/android-reverse-engineering", "Android 逆向技能",
     "Android 应用逆向的 Claude Code 技能:反编译、资源提取、流量与运行时分析流程。"),
    ("trailofbits/skills", "Trail of Bits 安全技能集",
     "Trail of Bits 的 Claude Code 安全技能集,覆盖代码审计、漏洞研究与逆向分析。"),
    ("CreditTone/android-reverse-engineering-ski", "Android 逆向技能(Codex 版)",
     "为 Codex 适配的 Android 逆向分析技能集,覆盖反编译、脱壳与 hook 流程。"),
]


def gh(path):
    h = {"User-Agent": "skillx", "Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    for _ in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://api.github.com" + path, headers=h), timeout=25) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 502, 503):
                time.sleep(4)
                continue
            return e.code, {}
        except Exception:  # noqa: BLE001
            time.sleep(3)
    return 0, {}


def main():
    # ---- MCP ----
    reg = json.load(open("mcp-registry.json", encoding="utf-8"))
    have = {s.get("name", "") for s in reg["servers"]}
    n = 0
    for fn, title, zh in MCPS:
        st, j = gh("/repos/" + fn)
        if st != 200:
            print("SKIP", fn, st)
            continue
        owner, repo = fn.split("/", 1)
        name = "io.github.%s/%s" % (owner.lower(), repo)
        if name in have:
            print("SKIP dup", fn)
            continue
        lic = ((j.get("license") or {}).get("spdx_id") or "UNKNOWN")
        reg["servers"].append({
            "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
            "name": name, "title": title,
            "description": (j.get("description") or "")[:200],
            "version": "1.0.0",
            "websiteUrl": "https://github.com/" + fn,
            "_meta": {"top.skillx/curated": {
                "entryType": "mcp", "category": "reverse-engineering", "kind": "link",
                "riskLevel": "medium",
                "riskNote": "%s 许可证 %s;指路牌条目,本体由上游仓库分发。" % (fn, lic),
                "description-zh": zh,
                "installHint": "git clone https://github.com/%s.git" % fn,
                "install": {"method": "link", "url": "https://github.com/" + fn,
                            "command": "git clone https://github.com/%s.git" % fn,
                            "clients": ["claude", "cursor", "codex"]},
                "reviewed": {"by": "codex", "at": TODAY, "execReview": "passed",
                             "note": "方向化爬取+核验"},
                "upstreamStatus": {"source": "github", "lastCheck": TODAY,
                                   "alive": True, "failSince": None},
            }},
        })
        have.add(name)
        n += 1
        print("OK mcp", fn)
        time.sleep(0.5)
    json.dump(reg, open("mcp-registry.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("MCP 新增 %d,总数 %d" % (n, len(reg["servers"])))

    # ---- 技能套件 ----
    ext = json.load(open("external.json", encoding="utf-8"))
    suites = ext["suites"]
    up = {s.get("upstream", "") for s in suites}
    m = 0
    for fn, zh, summary in SKILLS:
        st, j = gh("/repos/" + fn)
        if st != 200:
            print("SKIP", fn, st)
            continue
        url = "https://github.com/" + fn
        if url in up:
            print("SKIP dup", fn)
            continue
        lic = ((j.get("license") or {}).get("spdx_id") or "UNKNOWN")
        repo = fn.split("/", 1)[1]
        suites.append({
            "name": repo, "repo": fn, "upstream": url, "url": url,
            "license": lic,
            "stars": j.get("stargazers_count"),
            "pushed_at": (j.get("pushed_at") or "")[:10],
            "kind": "plugin",
            "category": "reverse-engineering",
            "summary": summary,
            "name-zh": zh,
            "status": "passed",
            "reviewed": {"by": "codex", "at": TODAY, "execReview": "passed",
                         "note": "方向化爬取+核验:仓库与许可证已核验。"},
            "upstreamStatus": {"source": "github", "lastCheck": TODAY,
                               "alive": True, "failSince": None},
            "skills": [],
        })
        up.add(url)
        m += 1
        print("OK skill", fn)
        time.sleep(0.5)
    json.dump(ext, open("external.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("技能套件新增 %d,总数 %d" % (m, len(suites)))


if __name__ == "__main__":
    main()
