#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""抓取插件/专家团仓库内的真实技能清单（SKILL.md / skills 目录），供 external.json 入库。"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN = os.environ.get("GH_TOKEN", "")

REPOS = [
    "P4nda0s/reverse-skills",
    "Masriyan/Claude-Code-CyberSecurity-Skill",
    "gl0bal01/malware-analysis-claude-skills",
    "incogbyte/android-reverse-engineering-claude-skill",
    "meirm/reverse-engineering-skill",
    "LichAmnesia/skill-lint",
    "highimpact-dev/skill-shield",
    "almasumdev/awesome-mobile-security-agent-skills",
    "Njones17/AI-agent-master-cyber-skills-list",
    "meltedinhex/analyst-ai-pack",
    "ibrdot/swe-re-expert",
]


def gh(path):
    h = {"User-Agent": "x"}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request("https://api.github.com" + path, headers=h)
    for _ in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 502, 503):
                time.sleep(4)
                continue
            return e.code, {}
        except Exception:  # noqa: BLE001
            time.sleep(3)
    return 0, {}


def tree(repo, branch):
    """取完整文件树。"""
    st, j = gh("/repos/%s/git/trees/%s?recursive=1" % (repo, branch))
    if st != 200:
        return []
    return [x.get("path", "") for x in (j.get("tree") or []) if x.get("type") == "blob"]


def pick_skills(paths):
    """从文件树里挑技能条目：SKILL.md 或 skills/ 下的 .md。"""
    out = {}
    for p in paths:
        pl = p.lower()
        base = p.split("/")[-1]
        if base.lower() == "skill.md":
            # 目录名即技能名
            parts = p.split("/")
            name = parts[-2] if len(parts) >= 2 else "skill"
            out[name] = p
        elif re.search(r"(^|/)skills?/", pl) and pl.endswith(".md") and "readme" not in base.lower():
            parts = p.split("/")
            name = base[:-3]
            out.setdefault(name, p)
    return out


def main():
    res = []
    for repo in REPOS:
        st, j = gh("/repos/" + repo)
        if st != 200:
            print("SKIP %-50s HTTP %d" % (repo, st))
            continue
        branch = j.get("default_branch") or "main"
        paths = tree(repo, branch)
        skills = pick_skills(paths)
        rec = {
            "repo": repo,
            "namespace": repo,
            "license": ((j.get("license") or {}).get("spdx_id") or "UNKNOWN"),
            "stars": j.get("stargazers_count"),
            "pushed_at": j.get("pushed_at"),
            "desc": (j.get("description") or "")[:160],
            "default_branch": branch,
            "skill_count": len(skills),
            "skills": [{"name": k, "path": v} for k, v in sorted(skills.items())[:80]],
        }
        res.append(rec)
        print("OK   %-50s 技能 %-4d license=%s" % (repo, len(skills), rec["license"]))
        sys.stdout.flush()
        time.sleep(1)

    p = os.path.join(ROOT, "scripts", "upstream-audit", "anti-reverse-suites.json")
    json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n写入 %s（%d 个仓库）" % (p, len(res)))


if __name__ == "__main__":
    main()
