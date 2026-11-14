#!/usr/bin/env python3
"""Skill X 套件收录器(docs/onboarding-pipeline.md 的机器化实现,纯标准库,支持多开源平台)。

用法:
  python scripts/ingest.py owner/repo [--branch BRANCH] [--out external.json] [--dry-run]
  python scripts/ingest.py https://gitlab.com/group/repo [--branch BRANCH]
  python scripts/ingest.py https://codeberg.org/owner/repo [--branch BRANCH]
  python scripts/ingest.py https://gitee.com/owner/repo [--branch BRANCH]
  python scripts/ingest.py https://example.com/suite.zip --out external.json
  python scripts/ingest.py ./local/path --out external.json

流程(SOP):拉取 -> 清点(manifest 发现/可执行面/许可证) -> 命名空间 -> upsert external.json
人工审查(verified 回填)由维护者在审查可执行面后完成,本脚本不自动置 verified。
"""
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "external.json"

EXEC_EXTS = {".py", ".sh", ".js", ".mjs", ".ts", ".ps1", ".bat", ".cmd", ".rb", ".pl"}
LICENSE_HINTS = [
    ("MIT", re.compile(r"MIT License|Permission is hereby granted, free of charge", re.I)),
    ("Apache-2.0", re.compile(r"Apache License,?\s*Version 2\.0|Apache-2\.0", re.I)),
    ("BSD-3-Clause", re.compile(r"Neither the name of .* nor the names of its contributors", re.I)),
    ("BSD-2-Clause", re.compile(r"Redistribution and use in source and binary forms", re.I)),
    ("ISC", re.compile(r"ISC License", re.I)),
    ("CC-BY-SA-4.0", re.compile(r"Creative Commons Attribution-ShareAlike 4\.0|CC BY-SA 4\.0", re.I)),
    ("CC-BY-4.0", re.compile(r"Creative Commons Attribution 4\.0|CC BY 4\.0", re.I)),
    ("CC0-1.0", re.compile(r"CC0 1\.0 Universal", re.I)),
]
UA = {"User-Agent": "skill-x-ingest/1.1"}
SKIP_PARTS = {".git", "node_modules", "__pycache__", "fixtures", "evals"}


def http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and ("github.com" in url or "codeload.github.com" in url):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def safe_extract_zip(zf: zipfile.ZipFile, dest: Path):
    dest_res = dest.resolve()
    for member in zf.infolist():
        target = (dest / member.filename).resolve()
        if dest_res != target and dest_res not in target.parents:
            raise ValueError(f"Unsafe zip path traversal: {member.filename}")
    zf.extractall(dest)


def parse_source(src: str):
    """返回 (kind, payload): github / gitlab / codeberg / gitee / zip-url / local / ssh"""
    if re.fullmatch(r"[\w.-]+/[\w.-]+", src):
        owner, repo = src.split("/", 1)
        return "github", (owner, repo)
    if src.startswith("git@"):
        return "ssh", src
    p = Path(src)
    if p.is_dir():
        return "local", p.resolve()
    if re.match(r"https?://", src):
        if re.search(r"\.(zip|tar\.gz|tgz)(\?|$)", src):
            return "zip-url", src
        u = urllib.parse.urlparse(src.rstrip("/"))
        host = u.netloc.lower().removeprefix("www.")
        path = u.path.strip("/").removesuffix(".git")
        if host == "github.com" and path.count("/") == 1:
            return "github", tuple(path.split("/", 1))
        if host == "gitlab.com" and "/" in path:
            return "gitlab", path
        if host == "codeberg.org" and path.count("/") == 1:
            return "codeberg", tuple(path.split("/", 1))
        if host == "gitee.com" and path.count("/") == 1:
            return "gitee", tuple(path.split("/", 1))
    raise SystemExit(f"[!] 无法识别来源格式: {src}(支持 owner/repo / GitHub|GitLab|Codeberg|Gitee URL / *.zip URL / 本地目录)")


def _extract_archive_bytes(data: bytes, is_zip: bool = False) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="skillx-ingest-"))
    if is_zip:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            safe_extract_zip(zf, tmp)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
            tf.extractall(tmp, filter="data")
    subdirs = [d for d in tmp.iterdir() if d.is_dir()]
    return subdirs[0] if len(subdirs) == 1 else tmp


def fetch_git_platform(kind: str, ident, branch: str | None) -> tuple[Path, str]:
    branches = [branch] if branch else []
    if not branch:
        try:
            if kind == "github":
                owner, repo = ident
                info = json.loads(http_get(f"https://api.github.com/repos/{owner}/{repo}", 15))
                branches.append(info.get("default_branch") or "main")
            elif kind == "gitlab":
                enc = urllib.parse.quote(ident, safe="")
                info = json.loads(http_get(f"https://gitlab.com/api/v4/projects/{enc}", 15))
                branches.append(info.get("default_branch") or "main")
            elif kind == "codeberg":
                owner, repo = ident
                info = json.loads(http_get(f"https://codeberg.org/api/v1/repos/{owner}/{repo}", 15))
                branches.append(info.get("default_branch") or "main")
            elif kind == "gitee":
                owner, repo = ident
                info = json.loads(http_get(f"https://gitee.com/api/v5/repos/{owner}/{repo}", 15))
                branches.append(info.get("default_branch") or "master")
        except Exception:
            pass
        branches += ["main", "master"]
    last_err = None
    for br in dict.fromkeys(b for b in branches if b):
        try:
            if kind == "github":
                owner, repo = ident
                url, is_zip = f"https://codeload.github.com/{owner}/{repo}/tar.gz/refs/heads/{br}", False
                label = f"{owner}/{repo}"
            elif kind == "gitlab":
                repo = ident.rsplit("/", 1)[-1]
                url, is_zip = f"https://gitlab.com/{ident}/-/archive/{br}/{repo}-{br}.tar.gz", False
                label = ident
            elif kind == "codeberg":
                owner, repo = ident
                url, is_zip = f"https://codeberg.org/{owner}/{repo}/archive/{br}.tar.gz", False
                label = f"{owner}/{repo}"
            else:
                owner, repo = ident
                url, is_zip = f"https://gitee.com/{owner}/{repo}/repository/archive/{br}.zip", True
                label = f"{owner}/{repo}"
            data = http_get(url, 60)
            base = _extract_archive_bytes(data, is_zip=is_zip)
            print(f"[+] 拉取成功 {label}@{br} ({len(data)//1024} KB)")
            return base, br
        except Exception as e:  # noqa: BLE001
            last_err = e
            print(f"[-] 分支 {br} 拉取失败: {e}")
    raise SystemExit(f"[!] 全部分支拉取失败,最后错误: {last_err}")


def fetch_zip_url(url: str) -> Path:
    data = http_get(url, 60)
    base = _extract_archive_bytes(data, is_zip=url.split("?", 1)[0].endswith(".zip"))
    print(f"[+] 下载解压成功 {url} ({len(data)//1024} KB)")
    return base


def scan_skills_dir(d: Path, depth: int = 3):
    if not d.is_dir():
        return []
    out = []
    for f in sorted(d.rglob("SKILL.md"), key=lambda p: p.as_posix()):
        rel = f.relative_to(d)
        if any(part in SKIP_PARTS for part in rel.parts):
            continue
        if len(rel.parts) <= depth + 1:
            out.append(f.parent)
    return out


def _resolve_plugin_skills(base: Path, doc: dict) -> list[Path]:
    skills = []
    seen = set()
    for plug in doc.get("plugins", []):
        src_rel = plug.get("source") or "./"
        plug_root = (base / src_rel).resolve() if isinstance(src_rel, str) else base.resolve()
        explicit = plug.get("skills") or []
        for rel in explicit:
            for root_cand in (plug_root, base):
                d = (root_cand / rel).resolve()
                if (d / "SKILL.md").is_file() and d not in seen:
                    seen.add(d)
                    skills.append(d)
        if not explicit and plug_root.is_dir():
            for d in scan_skills_dir(plug_root / "skills", depth=3) + scan_skills_dir(plug_root, depth=3):
                rd = d.resolve()
                if rd not in seen:
                    seen.add(rd)
                    skills.append(rd)
    return skills


def find_skill_paths(base: Path):
    """manifest 发现优先级,返回 (skill 目录列表, 发现方式)。"""
    mp = base / ".claude-plugin" / "marketplace.json"
    if mp.is_file():
        try:
            doc = json.loads(mp.read_text(encoding="utf-8"))
            skills = _resolve_plugin_skills(base, doc)
            if skills:
                return skills, ".claude-plugin/marketplace.json"
        except Exception:
            pass
    cp = base / ".codex-plugin" / "plugin.json"
    if cp.is_file():
        try:
            doc = json.loads(cp.read_text(encoding="utf-8"))
            rel = doc.get("skills")
            if rel:
                found = scan_skills_dir(base / rel)
                if found:
                    return found, ".codex-plugin/plugin.json"
        except Exception:
            pass
    wk = base / ".well-known" / "skills" / "index.json"
    if wk.is_file():
        try:
            doc = json.loads(wk.read_text(encoding="utf-8"))
            skills = []
            for s in doc.get("skills", []):
                d = (base / ".well-known" / "skills" / s.get("path", "")).parent
                if (d / "SKILL.md").is_file():
                    skills.append(d)
            if skills:
                return skills, ".well-known/skills/index.json"
        except Exception:
            pass
    for sub in ("skills", ".claude/skills", ".agents/skills", ".github/skills", "plugins"):
        found = scan_skills_dir(base / sub, depth=4)
        if found:
            return found, f"scan:{sub}/"
    found_any = scan_skills_dir(base, depth=4)
    if found_any:
        return found_any, "scan:tree"
    return [], "none"


def parse_frontmatter(text: str):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return fields


def detect_license(base: Path):
    for f in sorted(base.iterdir()):
        if f.is_file() and re.match(r"(LICEN[SC]E|COPYING|NOTICE)", f.name, re.I):
            head = f.read_text(encoding="utf-8", errors="replace")[:4000]
            for spdx, pat in LICENSE_HINTS:
                m = pat.search(head)
                if m:
                    line_no = head[: m.start()].count("\n") + 1
                    return spdx, f"{f.name}:L{line_no}"
            return "UNKNOWN", f"{f.name}(无白名单关键词命中)"
    return "UNKNOWN", "无 LICENSE 文件"


def scan_executables(base: Path):
    out = []
    for f in sorted(base.rglob("*"), key=lambda p: p.as_posix()):
        try:
            if f.is_symlink() or not f.is_file():
                continue
        except OSError:
            continue
        rel = f.relative_to(base).as_posix()
        if rel.startswith(".git/"):
            continue
        if f.suffix.lower() in EXEC_EXTS:
            out.append(rel)
        elif f.suffix == "":
            try:
                if f.open("rb").readline(80).startswith(b"#!"):
                    out.append(rel)
            except OSError:
                pass
    return out


def parse_cli(argv):
    args, opts = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a.lstrip("-")
            if "=" in key:
                k, v = key.split("=", 1)
                opts[k] = v
            elif i + 1 < len(argv) and not argv[i + 1].startswith("--") and key in ("out", "branch"):
                opts[key] = argv[i + 1]
                i += 1
            else:
                opts[key] = True
        else:
            args.append(a)
        i += 1
    return args, opts


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args, opts = parse_cli(sys.argv[1:])
    if not args:
        print(__doc__)
        return 1
    src = args[0]
    out_path = Path(opts.get("out", DEFAULT_OUT))
    dry = "dry-run" in opts
    branch = opts.get("branch") if isinstance(opts.get("branch"), str) else None

    kind, payload = parse_source(src)
    resolved_branch = branch or "main"
    if kind in ("github", "gitlab", "codeberg", "gitee"):
        base, resolved_branch = fetch_git_platform(kind, payload, branch)
        if kind == "gitlab":
            namespace = payload
            upstream = f"https://gitlab.com/{payload}"
        else:
            owner, repo = payload
            host = {"github": "github.com", "codeberg": "codeberg.org", "gitee": "gitee.com"}[kind]
            namespace = f"{owner}/{repo}" if kind == "github" else f"{kind}:{owner}/{repo}"
            upstream = f"https://{host}/{owner}/{repo}"
    elif kind == "zip-url":
        base = fetch_zip_url(payload)
        namespace = re.sub(r"\W+", "-", payload.split("//", 1)[-1])[:60]
        upstream = payload
    elif kind == "local":
        base = payload
        namespace = f"local/{base.name}"
        upstream = base.as_posix()
    else:
        raise SystemExit("[!] SSH 来源请改为:先 git clone 到本地,再用本地路径收录")

    skills_dirs, via = find_skill_paths(base)
    spdx, evidence = detect_license(base)
    executables = scan_executables(base)

    skills, seen_names = [], set()
    for d in skills_dirs:
        raw_txt = (d / "SKILL.md").read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(raw_txt)
        meta_version = ""
        m = re.search(r"version:\s*[\"']?([\w.-]+)", raw_txt)
        if m:
            meta_version = m.group(1)
        nm = fm.get("name") or d.name
        if nm in seen_names:
            nm = f"{d.parent.name}-{nm}"
        seen_names.add(nm)
        skills.append({
            "name": nm,
            "path": (d.resolve().relative_to(base.resolve()) / "SKILL.md").as_posix(),
            "description": fm.get("description", "")[:1024],
            "version": meta_version or fm.get("version", ""),
        })

    suite = {
        "namespace": namespace,
        "upstream": upstream,
        "branch": resolved_branch,
        "license": {"spdx": spdx, "evidence": evidence, "attribution": "保留上游 LICENSE 与署名" if spdx != "UNKNOWN" else "仅链接,不镜像内容"},
        "ingestedAt": str(date.today()),
        "verified": {"by": None, "at": None, "execReview": "pending"},
        "upstreamStatus": {"lastCheck": str(date.today()), "alive": True, "failSince": None},
        "manifestVia": via,
        "skills": skills,
        "executables": executables,
    }

    print(f"\n===== 收录清点报告: {namespace} =====")
    print(f"发现方式 : {via} | 分支: {resolved_branch}")
    print(f"skill 数 : {len(skills)}")
    for s in skills[:30]:
        print(f"  - {s['name']} ({s['path']})")
    if len(skills) > 30:
        print(f"  ... 共 {len(skills)} 个")
    print(f"许可证   : {spdx} | 证据: {evidence}")
    print(f"可执行面 : {len(executables)} 个")
    if dry:
        print("\n[dry-run] 未写入 external.json")
        return 0

    doc = {"schemaVersion": 1, "suites": []}
    if out_path.is_file():
        doc = json.loads(out_path.read_text(encoding="utf-8"))
    doc["suites"] = [s for s in doc.get("suites", []) if s.get("namespace") != namespace and s.get("repo") != namespace]
    doc["suites"].append(suite)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n[+] 已 upsert 到 {out_path} (suites: {len(doc['suites'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())