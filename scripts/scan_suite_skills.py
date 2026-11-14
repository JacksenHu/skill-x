#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""扫描插件/专家团仓库，抽取真实技能清单（SKILL.md 与其 description）。"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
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


def tree(repo):
    """取默认分支完整文件树。"""
    st, j = gh("/repos/" + repo)
    if st != 200:
        return None, []
    br = j.get("default_branch", "main")
    st2, t = gh("/repos/%s/git/trees/%s?recursive=1" % (repo, br))
    if st2 != 200:
        return br, []
    return br, [x.get("path", "") for x in (t.get("tree") or []) if x.get("type") == "blob"]


def fetch_text(repo, br, path):
    h = {"User-Agent": "x", "Accept": "text/plain"}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    u = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, br, path)
    try:
        req = urllib.request.Request(u, headers=h)
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def parse_skill_md(text):
    """从 SKILL.md 的 YAML frontmatter 抽 name/description。"""
    name, desc, ver = "", "", ""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if m:
        fm = m.group(1)
        for line in fm.splitlines():
            if line.startswith("name:"):
                name = line[5:].strip().strip('"\'')
            elif line.startswith("description:"):
                desc = line[12:].strip().strip('"\'')
            elif line.startswith("version:"):
                ver = line[8:].strip().strip('"\'')
    if not desc:
        # 取首个非空正文行
        body = text[m.end():] if m else text
        for line in body.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                desc = line[:200]
                break
    return name, desc, ver


def main():
    out = {}
    for repo in REPOS:
        br, files = tree(repo)
        if br is None:
            print("SKIP %s (仓库不可达)" % repo)
            continue
        skill_files = [f for f in files if f.endswith("SKILL.md")]
        if not skill_files:
            skill_files = [f for f in files if f.lower().endswith(".md") and "skill" in f.lower()][:20]
        skills = []
        for f in skill_files[:40]:
            txt = fetch_text(repo, br, f)
            if not txt:
                continue
            n, d, v = parse_skill_md(txt)
            if not n:
                n = os.path.basename(os.path.dirname(f)) or os.path.basename(f)
            skills.append({"name": n[:80], "path": f, "description": d[:400], "version": v})
            time.sleep(0.3)
        out[repo] = {"branch": br, "skills": skills}
        print("OK   %-52s %d 个技能" % (repo, len(skills)))
        sys.stdout.flush()
        time.sleep(1)

    p = ROOT / "scripts" / "upstream-audit" / "anti-reverse-suites.json"
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nwritten", p)


if __name__ == "__main__":
    main()
