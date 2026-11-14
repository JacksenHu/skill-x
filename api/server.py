#!/usr/bin/env python3
"""Skill X 统计与下载代理后端(零第三方依赖,Python 3.8+ 标准库)。

端点:
  POST /api/download          {"skill":"<name>","action":"copy"} -> 计数+1
  GET  /api/stats             -> {"counts": {"<skill>": n, ...}}
  GET  /api/health            -> {"ok": true}
  GET  /dl/<ns>/<skill>.tar.gz -> 白名单(registry.json)代理上游 codeload:
                                  计数 + 重打包为 <skill>/ 根 + 磁盘缓存
  GET  /v0/categories          -> 分类体系(id/中英文名/覆盖实体/各实体计数)
  GET  /v0/categories/<id>     -> 分类详情(各实体成员清单,?limit 控制每类条数)

安全:
- 仅监听 127.0.0.1(由 nginx 反代暴露)
- 单 IP 限速 60 次/分钟(超出 429)
- /dl/ 严格白名单,非白名单 403(防开放代理滥用)
- 计数写入参数化 SQL
"""
import io
import json
import os
import re
import sqlite3
import sys
import tarfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
DB = BASE / "stats.db"
CACHE = BASE / "cache"
REGISTRY_PATH = BASE / "registry.json"
MCP_REGISTRY_PATH = BASE.parent / "mcp-registry.json"
PACKS_REGISTRY_PATH = Path(os.environ.get("PACKS_REGISTRY", BASE.parent / "packs.json"))
SITE_DATA = Path(os.environ.get("SITE_DATA", "/www/wwwroot/skillx.yueliai.top/site-data.json"))
RATE_LIMIT = 60  # 次/分钟/IP
UA = {"User-Agent": "skill-x-api/1.1"}
_rate = {}
_rate_lock = threading.Lock()
_json_cache = {}
_json_lock = threading.Lock()

VERSION = "2026-11-15.1"


def _load_json_mtime(path: Path, default):
    if not path.is_file():
        return default
    try:
        st = path.stat().st_mtime_ns
    except OSError:
        return default
    key = str(path)
    with _json_lock:
        hit = _json_cache.get(key)
        if hit and hit[0] == st:
            return hit[1]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default
    with _json_lock:
        _json_cache[key] = (st, doc)
    return doc


def get_registry():
    return _load_json_mtime(REGISTRY_PATH, {"suites": []})


def get_mcp_registry():
    return _load_json_mtime(MCP_REGISTRY_PATH, {"servers": []})


def get_packs_registry():
    return _load_json_mtime(PACKS_REGISTRY_PATH, {"packs": []})


REGISTRY = get_registry()
MCP_REGISTRY = get_mcp_registry()
PACKS_REGISTRY = get_packs_registry()
VALID_KEY = re.compile(r"^[\w./-]{1,120}$")

CAT_KW = {
    "reverse-engineering": ["逆向", "反编译", "脱壳", "汇编", "ida", "ghidra", "radare", "补丁", "patch", "还原", "破解", "二进制", "固件", "elf", "pe", "exe", "dll", "apk", "so", "安卓", "混淆"],
    "pentest": ["渗透", "漏洞", "越权", "idor", "注入", "sql", "xss", "ssrf", "扫描", "红队", "靶场", "接口", "api", "鉴权", "认证", "oauth", "jwt", "csrf", "上传", "命令执行"],
    "malware": ["样本", "恶意", "病毒", "木马", "后门", "勒索", "c2", "ioc", "yara", "加壳", "免杀", "远控"],
    "forensics": ["内存", "转储", "dump", "进程", "指针", "偏移", "aob", "特征码", "基址", "崩溃"],
    "engineering-hygiene": ["测试", "回归", "验证", "质量", "审查", "纪律", "假红", "污染"],
    "network-engineering-defense": ["加壳", "脱壳", "混淆", "加解密", "防调试", "反调试", "加固", "防逆向", "反破解", "壳", "蓝队", "检测", "waf", "防护"],
    "defense": ["蓝队", "蜜罐", "防守", "soc", "siem", "edr", "wazuh", "应急", "狩猎", "waf", "ids", "ips", "suricata", "zeek"],
    "recon": ["侦察", "测绘", "子域名", "端口", "资产", "osint", "指纹"],
    "vuln": ["漏洞扫描", "poc", "cve", "nuclei", "xray", "nday"],
    "tunnel": ["代理", "隧道", "内网", "穿透", "转发", "socks"],
    "intel": ["情报", "cti", "ioc", "misp", "opencti", "威胁情报"],
    "memory-process": ["dma", "双机", "物理内存", "pcileech", "hypervisor", "注入"],
    "dev-workflow": ["开发", "流程", "工程", "ci", "部署", "调试"],
}


def gitmcp_url(website_url: str) -> str:
    """github.com/owner/repo -> gitmcp.io/owner/repo(即时 AI 上下文)。"""
    if not website_url:
        return ""
    m = re.match(r"https?://(?:www\.)?github\.com/([\w.-]+/[\w.-]+)", website_url)
    return f"https://gitmcp.io/{m.group(1)}" if m else ""


SKILL_TARGET_DIRS = {
    "claude": "~/.claude/skills/{name}/",
    "codex": ".agents/skills/{name}/",
    "cursor": ".cursor/skills/{name}/",
    "gemini": "~/.gemini/skills/{name}/",
    "generic": "<skillsRoot>/{name}/",
}

MCP_CONFIG_PATHS = {
    "claude": "~/.claude/.mcp.json",
    "cursor": "~/.cursor/mcp.json",
    "codex": "~/.codex/config.toml 的 mcp_servers 段",
    "vscode": ".vscode/mcp.json",
}


def tokenize(s: str):
    low = (s or "").lower()
    toks = set(w for w in re.findall(r"[a-z0-9][a-z0-9_.-]+", low) if len(w) >= 2)
    zh = re.sub(r"[^\u4e00-\u9fa5]", "", s or "")
    toks.update(zh[i:i + 2] for i in range(len(zh) - 1))
    return toks


def _load_site_data():
    fallback = BASE.parent / "showcase" / "dist" / "site-data.json"
    target = SITE_DATA if SITE_DATA.is_file() else fallback
    return _load_json_mtime(target, None)


def _pack_category(p):
    return (p.get("persona") or {}).get("scene") or p.get("category") or ""


def categories_list():
    data = _load_site_data()
    if data is None:
        return None
    skills = data.get("skills") or []
    mcps = data.get("mcps") or []
    packs = data.get("packs") or []
    tools = data.get("tools") or []
    out = []
    for m in data.get("categoryMeta") or []:
        cid = m.get("id")
        counts = {
            "skills": sum(1 for x in skills if x.get("category") == cid),
            "mcps": sum(1 for x in mcps if x.get("category") == cid),
            "packs": sum(1 for x in packs if _pack_category(x) == cid),
            "tools": sum(1 for x in tools if x.get("category") == cid),
        }
        counts["total"] = sum(counts.values())
        out.append({"id": cid, "name": m.get("name", ""), "nameEn": m.get("nameEn", ""),
                    "scope": m.get("scope") or [], "counts": counts})
    return {"categories": out, "metadata": {"count": len(out)}}


def category_detail(cid, limit=100):
    data = _load_site_data()
    if data is None:
        return None
    meta = next((m for m in (data.get("categoryMeta") or []) if m.get("id") == cid), None)
    if meta is None:
        return None
    sk = [x for x in (data.get("skills") or []) if x.get("category") == cid]
    mc = [x for x in (data.get("mcps") or []) if x.get("category") == cid]
    pk = [x for x in (data.get("packs") or []) if _pack_category(x) == cid]
    tl = [x for x in (data.get("tools") or []) if x.get("category") == cid]
    counts = {"skills": len(sk), "mcps": len(mc), "packs": len(pk), "tools": len(tl)}
    counts["total"] = sum(counts.values())
    members = {
        "skills": [{"name": x.get("name"), "nameZh": x.get("name-zh") or x.get("name"),
                    "kind": x.get("kind", ""), "page": x.get("page", "")} for x in sk[:limit]],
        "mcps": [{"name": x.get("name"), "title": x.get("title", ""), "kind": x.get("kind", ""),
                  "page": x.get("page", "")} for x in mc[:limit]],
        "packs": [{"slug": x.get("slug"), "displayName": x.get("displayName", ""),
                   "displayNameEn": x.get("displayNameEn", ""), "page": x.get("page", "")} for x in pk[:limit]],
        "tools": [{"slug": x.get("slug"), "name": x.get("name"), "nameZh": x.get("nameZh", ""),
                   "page": x.get("page", "")} for x in tl[:limit]],
    }
    truncated = {"skills": len(sk) > limit, "mcps": len(mc) > limit,
                 "packs": len(pk) > limit, "tools": len(tl) > limit}
    return {"category": {"id": cid, "name": meta.get("name", ""), "nameEn": meta.get("nameEn", ""),
                         "scope": meta.get("scope") or [], "counts": counts},
            "members": members,
            "metadata": {"limit": limit, "truncated": truncated}}


def recommend(query: str, top: int = 6):
    data = _load_site_data()
    if data is None:
        return None
    toks = tokenize(query)
    low = (query or "").lower()
    cat_boost = {}
    for cat, kws in CAT_KW.items():
        n = sum(1 for k in kws if k in low)
        if n:
            cat_boost[cat] = n * 6
    scored = []
    for sk in data.get("skills", []):
        score, why = 0, set()
        nm = f"{sk.get('name','')} {sk.get('name-zh','')}".lower()
        desc = f"{sk.get('description','')} {sk.get('description-zh','')}".lower()
        for t in toks:
            if t in nm:
                score += 10
                why.add(t)
            elif t in desc:
                score += 3
                why.add(t)
        c = sk.get("category", "")
        if cat_boost.get(c):
            score += cat_boost[c]
            why.add(c)
        if score > 0:
            scored.append({"skill": sk, "score": score, "why": sorted(why)[:6]})
    for pk in data.get("packs", []):
        score, why = 0, set()
        pers = pk.get("persona") or {}
        nm = f"{pk.get('displayName','')} {pk.get('displayNameEn','')} {pk.get('slug','')} {pk.get('skill','')}".lower()
        desc = f"{pk.get('summary','')} {pers.get('role','')} {pers.get('tagline','')}".lower()
        mrefs = " ".join(f"{m.get('ref','')} {m.get('name','')}" for m in pk.get("members", [])).lower()
        for t in toks:
            if t in nm:
                score += 10
                why.add(t)
            elif t in desc or t in mrefs:
                score += 3
                why.add(t)
        c = pers.get("scene", "")
        if cat_boost.get(c):
            score += cat_boost[c]
            why.add(c)
        if score > 0:
            scored.append({"pack": pk, "score": score + 2, "why": sorted(why)[:6]})  # 编排层优先 +2
    for mc in data.get("mcps", []):
        score, why = 0, set()
        nm = f"{mc.get('name','')} {mc.get('title','')}".lower()
        desc = f"{mc.get('description','')} {mc.get('description-zh','')}".lower()
        for t in toks:
            if t in nm:
                score += 10
                why.add(t)
            elif t in desc:
                score += 3
                why.add(t)
        c = mc.get("category", "")
        if cat_boost.get(c):
            score += cat_boost[c]
            why.add(c)
        if score > 0:
            scored.append({"mcp": mc, "score": score, "why": sorted(why)[:6]})
    for tl in data.get("tools", []):
        score, why = 0, set()
        nm = f"{tl.get('name','')} {tl.get('nameZh','')} {tl.get('slug','')}".lower()
        desc = f"{tl.get('summary','')}".lower()
        for t in toks:
            if t in nm:
                score += 9
                why.add(t)
            elif t in desc:
                score += 3
                why.add(t)
        c = tl.get("category", "")
        if cat_boost.get(c):
            score += cat_boost[c]
            why.add(c)
        if score > 0:
            scored.append({"tool": tl, "score": score, "why": sorted(why)[:6]})
    scored.sort(key=lambda x: -x["score"])
    out = []
    for item in scored[:top]:
        if "mcp" in item:
            mc = item["mcp"]
            out.append({
                "name": mc.get("name"),
                "name-zh": mc.get("title") or mc.get("name"),
                "kind": mc.get("entryType", "mcp"),
                "description": mc.get("description", ""),
                "description-zh": mc.get("description-zh", ""),
                "category": mc.get("category", ""),
                "suite": None,
                "page": mc.get("page", ""),
                "install": mc.get("installHint") or (mc.get("install") or {}).get("command") or f"GET /v0/servers/{mc.get('name')}/install",
                "score": item["score"], "matched": item["why"],
            })
            continue
        if "tool" in item:
            tl = item["tool"]
            out.append({
                "name": tl.get("name"),
                "name-zh": tl.get("nameZh") or tl.get("name"),
                "kind": "tool",
                "description": tl.get("summary", ""),
                "description-zh": tl.get("summary", ""),
                "category": tl.get("category", ""),
                "suite": None,
                "page": tl.get("page", ""),
                "install": tl.get("deployCommand", ""),
                "score": item["score"], "matched": item["why"],
            })
            continue
        if "pack" in item:
            pk = item["pack"]
            pers = pk.get("persona") or {}
            out.append({
                "name": pk.get("skill") or pk.get("slug"),
                "name-zh": pk.get("displayName"),
                "kind": "pack",
                "description": pk.get("summaryEn", ""),
                "description-zh": pk.get("summary", ""),
                "category": pers.get("scene", ""),
                "suite": None,
                "page": pk.get("page", ""),
                "install": pk.get("installPrompt", ""),
                "score": item["score"], "matched": item["why"],
            })
            continue
        sk = item["skill"]
        out.append({
            "name": sk.get("name"), "name-zh": sk.get("name-zh"), "kind": sk.get("kind"),
            "description": sk.get("description"), "description-zh": sk.get("description-zh"),
            "category": sk.get("category"), "suite": sk.get("suite"), "page": sk.get("page"),
            "install": sk.get("install"), "score": item["score"], "matched": item["why"],
        })
    return out



def db():
    conn = sqlite3.connect(DB, timeout=5.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("CREATE TABLE IF NOT EXISTS counts(skill TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0, updated TEXT)")
    return conn


def bump(skill: str):
    conn = db()
    with conn:
        conn.execute(
            "INSERT INTO counts(skill, n, updated) VALUES(?, 1, datetime('now')) "
            "ON CONFLICT(skill) DO UPDATE SET n = n + 1, updated = datetime('now')",
            (skill,))
    conn.close()


def count_of(skill: str) -> int:
    conn = db()
    row = conn.execute("SELECT n FROM counts WHERE skill = ?", (skill,)).fetchone()
    conn.close()
    return int(row[0]) if row else 0


def all_counts():
    conn = db()
    rows = conn.execute("SELECT skill, n FROM counts").fetchall()
    conn.close()
    return {k: v for k, v in rows}


def mcp_passed():
    """只放出人工审查通过的条目(MCP/plugin),形状对齐官方 Registry 响应。"""
    out = []
    for s in get_mcp_registry().get("servers", []):
        cur = (s.get("_meta") or {}).get("top.skillx/curated") or {}
        if (cur.get("reviewed") or {}).get("execReview") != "passed":
            continue
        pub = {k: v for k, v in s.items() if k != "_meta"}
        out.append({
            "server": pub,
            "_meta": {
                "top.skillx/curated": {k: cur[k] for k in ("description-zh", "category", "kind", "riskLevel", "installHint", "entryType") if k in cur},
                "io.modelcontextprotocol.registry/official": {
                    "status": "active",
                    "publishedAt": (cur.get("reviewed") or {}).get("at"),
                    "isLatest": True,
                },
            },
        })
    return out


def mcp_find(name: str):
    """按 name 找已过审条目(原始 server.json + curated)。"""
    for s in get_mcp_registry().get("servers", []):
        if s.get("name") != name:
            continue
        cur = (s.get("_meta") or {}).get("top.skillx/curated") or {}
        if (cur.get("reviewed") or {}).get("execReview") == "passed":
            return s, cur
    return None, None


def mcp_install_descriptor(name: str):
    """生成应用程序可直接用于 安装/连接 的结构化描述。
    远程型:config={type,url};本地型:config={command,args,env}。
    clientSnippets 给主流客户端可直接写入其 MCP 配置的 JSON 片段。
    requiredSecrets 声明应用需向用户收集哪些密钥(不落库)。"""
    s, cur = mcp_find(name)
    if not s:
        return None
    pkgs = s.get("packages") or []
    remotes = s.get("remotes") or []
    title = s.get("title") or name
    short = name.split("/")[-1]
    secrets = []
    install = cur.get("install") or {}
    if not pkgs and not remotes:
        # plugin 指路牌条目:无包无端点,只返回官方安装指引
        if not install:
            return None
        kind = "link"
        config = {"method": install.get("method", "link"), "command": install.get("command", ""), "url": install.get("url", "")}
        client_snippets = {}
    elif remotes:
        r = remotes[0]
        kind = "remote"
        config = {"type": r.get("type", "streamable-http"), "url": r.get("url", "")}
        for h in r.get("headers") or []:
            if h.get("isSecret"):
                secrets.append({"name": h.get("name"), "description": h.get("description", ""), "isRequired": bool(h.get("isRequired"))})
        client_snippets = {
            "claude": {"mcpServers": {short: {"type": "http", "url": config["url"]}}},
            "cursor": {"mcpServers": {short: {"url": config["url"]}}},
            "codex": {"mcp_servers": {short: {"url": config["url"]}}},
            "vscode": {"servers": {short: {"type": "http", "url": config["url"]}}},
        }
    elif pkgs:
        p = pkgs[0]
        kind = "local"
        rt = p.get("registryType", "npm")
        ident = p.get("identifier", "")
        ver = p.get("version", "")
        runner = {"npm": "npx", "pypi": "uvx", "nuget": "dnx", "oci": "docker", "mcpb": "mcpb"}.get(rt, "npx")
        if runner == "npx":
            args = ["-y", f"{ident}@{ver}" if ver else ident]
        elif runner == "uvx":
            args = [f"{ident}=={ver}" if ver else ident]
        else:
            args = [ident]
        for a in p.get("packageArguments") or []:
            if a.get("type") == "positional" and a.get("value"):
                args.append(str(a["value"]))
            elif a.get("type") == "named" and a.get("name"):
                args.append(str(a["name"]))
                if a.get("value") is not None and str(a.get("value")) != "":
                    args.append(str(a["value"]))
        env = {}
        for ev in p.get("environmentVariables") or []:
            env[ev.get("name", "")] = ""
            if ev.get("isSecret"):
                secrets.append({"name": ev.get("name"), "description": ev.get("description", ""), "isRequired": bool(ev.get("isRequired"))})
        config = {"command": runner, "args": args, "env": env}
        client_snippets = {
            "claude": {"mcpServers": {short: {"command": runner, "args": args, "env": env}}},
            "cursor": {"mcpServers": {short: {"command": runner, "args": args, "env": env}}},
            "codex": {"mcp_servers": {short: {"command": runner, "args": args, "env": env}}},
            "vscode": {"servers": {short: {"type": "stdio", "command": runner, "args": args, "env": env}}},
        }
    gm = gitmcp_url(s.get("websiteUrl") or (s.get("repository") or {}).get("url") or "")
    copy_config = (client_snippets.get("claude")
                   or ({"mcpServers": {short: {"type": "http", "url": gm}}} if gm else {}))
    return {
        "name": name, "title": title, "version": s.get("version", ""), "kind": kind,
        "entryType": cur.get("entryType", "mcp"),
        "install": install,
        "config": config,
        "requiredSecrets": secrets,
        "clientSnippets": client_snippets,
        "gitmcpUrl": gm,
        "copyConfig": copy_config,
        "configPaths": MCP_CONFIG_PATHS,
        "riskLevel": cur.get("riskLevel", "medium"),
        "riskNote": cur.get("riskNote", ""),
    }


def pack_passed():
    """只放出人工审查通过的专家团。"""
    return [p for p in get_packs_registry().get("packs", [])
            if (p.get("reviewed") or {}).get("execReview") == "passed"]


def pack_find(slug: str):
    """按 slug 找已过审专家团。"""
    for p in get_packs_registry().get("packs", []):
        if p.get("slug") == slug and (p.get("reviewed") or {}).get("execReview") == "passed":
            return p
    return None


def pack_public(p, detail: bool = False):
    """对外专家团形状:列表只放摘要;详情含完整成员安装描述符(含 MCP 接入描述)。"""
    members = []
    for m in p.get("members") or []:
        item = {
            "type": m.get("type"), "ref": m.get("ref"),
            "name": m.get("name", m.get("ref")),
            "title": m.get("title", m.get("ref")),
            "resolved": bool(m.get("resolved")),
            "optional": bool(m.get("optional")),
        }
        if detail:
            item.update({
                "description-zh": m.get("description-zh", ""),
                "category": m.get("category", ""),
                "page": m.get("page", ""),
                "install": m.get("install", ""),
                "installPath": m.get("installPath", ""),
                "note": m.get("note", ""),
            })
            if m.get("type") == "mcp" and m.get("resolved"):
                d = mcp_install_descriptor(m.get("ref"))
                if d:
                    item["mcpInstall"] = d
        members.append(item)
    out = {
        "slug": p.get("slug"),
        "displayName": p.get("displayName"),
        "displayNameEn": p.get("displayNameEn"),
        "persona": p.get("persona") or {},
        "summary": p.get("summary", ""),
        "summaryEn": p.get("summaryEn", ""),
        "origin": p.get("origin", "own"),
        "skill": p.get("skill", ""),
        "install": p.get("install", ""),
        "upstream": p.get("upstream"),
        "license": (p.get("license") or {}).get("spdx", ""),
        "memberCount": len(members),
        "degraded": bool(p.get("degraded")),
        "missingMembers": p.get("missingMembers") or [],
        "members": members,
        "page": f"/packages/{p.get('slug')}.html",
        "installDoc": "/install/pack-install.md",
        "gitmcpUrl": gitmcp_url(p.get("upstream") or "https://github.com/JacksenHu/skill-x"),
        "copyConfig": {"mcpServers": {"skill-x": {"type": "http", "url": "https://gitmcp.io/JacksenHu/skill-x"}}},
        "skillTargetDirs": SKILL_TARGET_DIRS,
        "reviewed": p.get("reviewed") or {},
        "upstreamStatus": p.get("upstreamStatus") or {},
    }
    if detail:
        out["content"] = p.get("content", "")
        out["installMd"] = f"/v0/packs/{p.get('slug')}/install.md"
    return out


def pack_install_md(p) -> str:
    """生成专家团专属安装契约(markdown,给 Agent 读的完整安装步骤)。"""
    slug = p.get("slug")
    persona = p.get("persona") or {}
    members = p.get("members") or []
    counts = {}
    for m in members:
        counts[m.get("type")] = counts.get(m.get("type"), 0) + 1
    L = [f"# 专家团安装契约:{p.get('displayName')}({p.get('displayNameEn')}, {slug})",
         "",
         f"> 来源:https://skillx.yueliai.top/v0/packs/{slug}",
         "", "## 专家团", "",
         f"- 角色:{persona.get('role', '')}",
         f"- 简介:{p.get('summary', '')}",
         "- 成员:{n} 个(本站技能 {own} / 社区技能 {ext} / MCP {mcp} / 工具 {tool} / 知识库 {kb})".format(
             n=len(members), own=counts.get("own-skill", 0), ext=counts.get("ext-skill", 0),
             mcp=counts.get("mcp", 0), tool=counts.get("tool", 0), kb=counts.get("kb", 0)),
         ]
    if p.get("degraded"):
        L.append(f"- 注意:成员暂不可用({', '.join(p.get('missingMembers') or [])}),安装时跳过并说明")
    L += ["", "## 安装步骤", ""]
    idx = 1
    if p.get("install"):
        L += [f"### 第 {idx} 步:安装专家团编排技能(meta-skill)", "", "```bash", p["install"], "```", ""]
        idx += 1
    L += [f"### 第 {idx} 步:按顺序安装成员", ""]
    for i, m in enumerate(members, 1):
        title = m.get("title") or m.get("ref")
        L.append(f"#### {idx}.{i} {title}({m.get('type')}: {m.get('ref')})")
        L.append("")
        if not m.get("resolved"):
            L += ["- 状态:不可用(已下架/未收录),跳过并向用户说明。", ""]
            continue
        if m.get("type") == "mcp":
            L += [f"- 取接入描述:`GET /v0/servers/{m.get('ref')}/install`(含 claude/cursor/codex/vscode 客户端片段)。",
                  "- 需要密钥时向用户索要;密钥只在本地写入客户端配置,不经过本站。", ""]
            continue
        cmd = m.get("install") or ""
        if cmd:
            L += ["```bash", cmd, "```", ""]
        else:
            L += [f"- 无标准安装命令;详情页:{m.get('page') or '(见专家团详情)'}", ""]
    L += [f"### 第 {idx + 1} 步:回报安装(可选)", "",
          "```bash",
          f"curl -s -X POST -H \"Content-Type: application/json\" -d '{{\"slug\":\"{slug}\"}}' https://skillx.yueliai.top/api/pack/install",
          "```", "",
          "## 失败与回退", "",
          "- 单个成员失败:记录原因,继续安装其余成员,最后汇总。",
          "- API 不可达:改用橱窗页人工指引。",
          "- 成员安装失败时记录原因、继续其余成员,最后汇总。", "",
          "## 验收", "",
          "安装完成后逐项报告:已装成员(名称/类型/安装方式)、未装成员及原因、专家团 meta-skill 是否可被 Agent 加载。", ""]
    return "\n".join(L) + "\n"


def rate_ok(ip: str) -> bool:
    now = time.time()
    with _rate_lock:
        if len(_rate) > 4096:
            stale = [k for k, v in _rate.items() if not v or now - v[-1] >= 60]
            for k in stale:
                _rate.pop(k, None)
        hits = [t for t in _rate.get(ip, []) if now - t < 60]
        if len(hits) >= RATE_LIMIT:
            _rate[ip] = hits
            return False
        hits.append(now)
        _rate[ip] = hits
        return True


def find_suite(ns: str):
    for suite in get_registry().get("suites", []):
        if suite.get("namespace") == ns:
            return suite
    return None


def _pick_skill_prefix(members, suite, skill: str):
    """Locate SKILL.md for one skill inside the upstream tarball.

    Upstream layouts are not uniform: skills/<name>/, repo root, .github/skills/...,
    plugins/..., test/fixtures/...  registry.json records the repo-relative path per
    skill (see scripts/sync_api_registry.py); keep the old layouts as fallback.
    """
    files = [m.name for m in members if m.isfile()]
    root = ""
    for m in members:
        if "/" in m.name:
            root = m.name.split("/", 1)[0] + "/"
            break
    rel = ((suite.get("paths") or {}).get(skill) or "").replace("\\", "/").lstrip("./")
    candidates = []
    if rel:
        candidates.append(rel)
    candidates += [f"skills/{skill}/SKILL.md", f"{skill}/SKILL.md", "SKILL.md"]
    for cand in candidates:
        full = root + cand
        if full in files:
            return full[: -len("SKILL.md")]
    for cand in candidates:
        if cand == "SKILL.md":
            continue
        suffix = "/" + cand
        for name in files:
            if name.endswith(suffix):
                return name[: -len("SKILL.md")]
    return None


def _tarball_url(suite) -> str:
    branch = suite.get("branch", "main")
    upstream = (suite.get("upstream") or "").rstrip("/")
    if "gitlab.com/" in upstream:
        path = upstream.split("gitlab.com/", 1)[1].removesuffix(".git")
        repo = path.rsplit("/", 1)[-1]
        return f"https://gitlab.com/{path}/-/archive/{branch}/{repo}-{branch}.tar.gz"
    if "codeberg.org/" in upstream:
        path = upstream.split("codeberg.org/", 1)[1].removesuffix(".git")
        return f"https://codeberg.org/{path}/archive/{branch}.tar.gz"
    ns = suite["namespace"].split(":", 1)[-1]
    owner, repo = ns.split("/", 1)
    return f"https://codeload.github.com/{owner}/{repo}/tar.gz/refs/heads/{branch}"


def fetch_repack(suite, skill: str) -> bytes:
    """Fetch the upstream tarball, extract this skill, repack with <skill>/ as root."""
    url = _tarball_url(suite)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf_probe:
        prefix = _pick_skill_prefix(tf_probe.getmembers(), suite, skill)
    if not prefix:
        raise FileNotFoundError(f"skill {skill} not found in upstream tarball")
    out = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf_in, \
         tarfile.open(fileobj=out, mode="w:gz") as tf_out:
        for m in tf_in.getmembers():
            if not m.name.startswith(prefix):
                continue
            rel = m.name[len(prefix):].lstrip("/")
            if not rel or ".." in rel.split("/"):
                continue
            if not (m.isdir() or m.isreg()):
                continue
            m2 = tarfile.TarInfo(f"{skill}/{rel}")
            m2.type, m2.mode, m2.mtime = m.type, m.mode & 0o755, m.mtime
            if m.isdir():
                tf_out.addfile(m2)
            elif m.isreg():
                m2.size = m.size
                tf_out.addfile(m2, tf_in.extractfile(m))
    return out.getvalue()


class Handler(BaseHTTPRequestHandler):
    server_version = "SkillX/1.0"

    def log_message(self, fmt, *args):
        pass

    def _ip(self):
        return self.headers.get("X-Real-IP") or self.client_address[0]

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _text(self, text, ctype="text/plain; charset=utf-8", code=200):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _guarded(self):
        if not rate_ok(self._ip()):
            self._json({"error": "rate limited"}, 429)
            return False
        return True

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            return self._json({"ok": True, "version": VERSION})
        if not self._guarded():
            return
        if path == "/api/stats":
            return self._json({"counts": all_counts()})
        if path == "/v0/servers":
            qs = urllib.parse.parse_qs(urlparse(self.path).query)
            try:
                limit = max(1, min(int(qs.get("limit", ["100"])[0]), 100))
            except ValueError:
                limit = 100
            items = mcp_passed()
            cursor = qs.get("cursor", [""])[0]
            start = 0
            if cursor:
                for i, it in enumerate(items):
                    if f"{it['server']['name']}:{it['server']['version']}" == cursor:
                        start = i + 1
                        break
            page = items[start:start + limit]
            nxt = None
            if start + limit < len(items) and page:
                nxt = f"{page[-1]['server']['name']}:{page[-1]['server']['version']}"
            return self._json({"servers": page, "metadata": {"nextCursor": nxt, "count": len(page)}})
        if path == "/v0/packs":
            qs = urllib.parse.parse_qs(urlparse(self.path).query)
            try:
                limit = max(1, min(int(qs.get("limit", ["100"])[0]), 100))
            except ValueError:
                limit = 100
            items = pack_passed()
            cursor = qs.get("cursor", [""])[0]
            start = 0
            if cursor:
                for i, it in enumerate(items):
                    if it.get("slug") == cursor:
                        start = i + 1
                        break
            page_packs = items[start:start + limit]
            nxt_pack = None
            if start + limit < len(items) and page_packs:
                nxt_pack = page_packs[-1].get("slug")
            return self._json({"packs": [pack_public(p) for p in page_packs],
                               "metadata": {"nextCursor": nxt_pack, "count": len(page_packs)}})
        if path == "/v0/categories":
            res = categories_list()
            if res is None:
                return self._json({"error": "site data unavailable"}, 503)
            return self._json(res)
        m_cat = re.fullmatch(r"/v0/categories/([a-z0-9-]{2,64})", path)
        if m_cat:
            qs_cat = urllib.parse.parse_qs(urlparse(self.path).query)
            try:
                limit = max(1, min(int(qs_cat.get("limit", ["100"])[0]), 1000))
            except ValueError:
                limit = 100
            res = category_detail(m_cat.group(1), limit)
            if res is None:
                return self._json({"error": "category not found"}, 404)
            return self._json(res)
        m_pack_md = re.fullmatch(r"/v0/packs/([a-z0-9-]{3,41})/install\.md", path)
        if m_pack_md:
            p = pack_find(m_pack_md.group(1))
            if not p:
                return self._json({"error": "pack not found or not reviewed"}, 404)
            return self._text(pack_install_md(p), "text/markdown; charset=utf-8")
        m_pack = re.fullmatch(r"/v0/packs/([a-z0-9-]{3,41})", path)
        if m_pack:
            p = pack_find(m_pack.group(1))
            if not p:
                return self._json({"error": "pack not found or not reviewed"}, 404)
            return self._json(pack_public(p, detail=True))
        m_inst = re.fullmatch(r"/v0/servers/([\w.-]+(?:/[\w.-]+)?)/install", path)
        if m_inst:
            d = mcp_install_descriptor(m_inst.group(1))
            if not d:
                return self._json({"error": "server not found or not reviewed"}, 404)
            return self._json(d)
        if path == "/api/recommend":
            qs = urllib.parse.parse_qs(urlparse(self.path).query)
            q = (qs.get("q") or qs.get("query") or [""])[0]
            if not q.strip():
                return self._json({"error": "missing query param q"}, 400)
            res = recommend(q)
            if res is None:
                return self._json({"error": "site data unavailable"}, 503)
            return self._json({"query": q, "results": res})
        m = re.fullmatch(r"/dl/([\w.-]+/[\w.-]+)/([\w.-]+)\.tar\.gz", path)
        if m:
            return self._dl(m.group(1), m.group(2))
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/download", "/api/recommend", "/api/mcp/install", "/api/mcp/connect",
                        "/api/plugin/install", "/api/pack/install"):
            return self._json({"error": "not found"}, 404)
        if not self._guarded():
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 4096:
                return self._json({"error": "payload too large"}, 413)
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return self._json({"error": "bad json"}, 400)
        if path == "/api/mcp/connect":
            name = str(body.get("name", "")).strip()
            client = str(body.get("client", "claude")).strip().lower()
            secrets = body.get("secrets") or {}
            if not name or not VALID_KEY.match(name):
                return self._json({"error": "bad name"}, 400)
            d = mcp_install_descriptor(name)
            if not d:
                return self._json({"error": "server not found or not reviewed"}, 404)
            if client not in d["clientSnippets"]:
                return self._json({"error": f"unsupported client, use one of {sorted(d['clientSnippets'])}"}, 400)
            missing = [s["name"] for s in d["requiredSecrets"] if s.get("isRequired") and not secrets.get(s["name"])]
            if missing:
                return self._json({"error": "missing required secrets", "missing": missing}, 400)
            # 内存中把密钥填进客户端片段返回;不落库、不写日志
            snippet = json.loads(json.dumps(d["clientSnippets"][client]))
            srv_key = next(iter(next(iter(snippet.values())).keys()))
            node = next(iter(snippet.values()))[srv_key]
            if d["kind"] == "local":
                node.setdefault("env", {})
                for k, v in secrets.items():
                    if k in node["env"] or any(s["name"] == k for s in d["requiredSecrets"]):
                        node["env"][k] = v
            else:
                if secrets:
                    node.setdefault("headers", {})
                    for k, v in secrets.items():
                        node["headers"][k] = v
            bump(f"mcp-connect:{name}")
            return self._json({"ok": True, "name": name, "client": client, "configSnippet": snippet, "n": count_of(f"mcp-connect:{name}")})
        if path == "/api/mcp/install":
            name = str(body.get("name", "")).strip()
            if not name or not VALID_KEY.match(name):
                return self._json({"error": "bad name"}, 400)
            s, _ = mcp_find(name)
            if not s:
                return self._json({"error": "server not found or not reviewed"}, 404)
            bump(f"mcp:{name}")
            return self._json({"ok": True, "name": name, "n": count_of(f"mcp:{name}")})
        if path == "/api/plugin/install":
            name = str(body.get("name", "")).strip()
            if not name or not VALID_KEY.match(name):
                return self._json({"error": "bad name"}, 400)
            s, cur = mcp_find(name)
            if not s or cur.get("entryType", "mcp") != "plugin":
                return self._json({"error": "plugin not found or not reviewed"}, 404)
            bump(f"plugin:{name}")
            return self._json({"ok": True, "name": name, "n": count_of(f"plugin:{name}")})
        if path == "/api/pack/install":
            slug = str(body.get("slug", "")).strip()
            if not slug or not re.fullmatch(r"[a-z0-9-]{3,41}", slug):
                return self._json({"error": "bad slug"}, 400)
            if not pack_find(slug):
                return self._json({"error": "pack not found or not reviewed"}, 404)
            bump(f"pack:{slug}")
            return self._json({"ok": True, "slug": slug, "n": count_of(f"pack:{slug}")})
        if path == "/api/recommend":
            q = str(body.get("query") or body.get("q") or "").strip()
            if not q:
                return self._json({"error": "missing query"}, 400)
            res = recommend(q)
            if res is None:
                return self._json({"error": "site data unavailable"}, 503)
            return self._json({"query": q, "results": res})
        action = str(body.get("action", "copy")).strip()[:24]
        skill = str(body.get("skill", "")).strip()
        if not skill or not VALID_KEY.match(skill):
            return self._json({"error": "bad skill"}, 400)
        bump(skill)
        self._json({"ok": True, "skill": skill, "action": action, "n": count_of(skill)})

    def _dl(self, ns: str, skill: str):
        suite = find_suite(ns)
        if not suite or skill not in (suite.get("skills") or []):
            return self._json({"error": "not in whitelist"}, 403)
        CACHE.mkdir(exist_ok=True)
        br = re.sub(r"[^\w.-]+", "-", suite.get("branch", "main"))
        cache_file = CACHE / f"{ns.replace('/', '--').replace(':', '--')}--{br}--{skill}.tar.gz"
        bump(f"{ns}/{skill}")
        if cache_file.is_file():
            data = cache_file.read_bytes()
        else:
            try:
                data = fetch_repack(suite, skill)
            except Exception as e:  # noqa: BLE001
                return self._json({"error": f"upstream fetch failed: {e}"}, 502)
            tmp_file = cache_file.with_suffix(f".{threading.get_ident()}.tmp")
            tmp_file.write_bytes(data)
            os.replace(tmp_file, cache_file)
        self.send_response(200)
        self.send_header("Content-Type", "application/gzip")
        self.send_header("Content-Disposition", f'attachment; filename="{skill}.tar.gz"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)


def watch_reload():
    """源码 mtime 变化时自动重启(部署新版本后无需手动重启进程)。"""
    src = Path(__file__).resolve()
    try:
        mtime = src.stat().st_mtime
    except OSError:
        return
    while True:
        time.sleep(30)
        try:
            if src.stat().st_mtime != mtime:
                print("source changed, reloading…", flush=True)
                os.execv(sys.executable, [sys.executable, str(src)] + sys.argv[1:])
        except OSError:
            continue


def main():
    threading.Thread(target=watch_reload, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", 8787), Handler)
    print("skill-x api listening on 127.0.0.1:8787", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
