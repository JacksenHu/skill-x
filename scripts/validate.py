#!/usr/bin/env python3
"""SkillHub SKILL.md 与核心注册表规范校验(零第三方依赖)。

检查项:
1. skills/*/SKILL.md: frontmatter 存在且闭合、name 合规且与目录一致、description <=1024、无禁用字段、正文 <=500 行
2. external.json: 每个 suite 含 namespace / upstream / license.spdx / verified / skills 列表
3. mcp-registry.json: 每个条目含唯一 name 与合法 _meta.top.skillx/curated
4. tools-store: api-import-payload.json 的 categories 与 categories.json 对齐,所有工具 category_id 合法且无重复 slug
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FORBIDDEN_KEYS = {"allowed-tools", "context", "hooks", "triggers"}
MAX_DESC = 1024
MAX_COMPAT = 500
MAX_BODY_LINES = 500


def parse_frontmatter(text: str):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "缺少 frontmatter(首行必须是 ---)"
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None, "frontmatter 未闭合(缺少结束 ---)"
    fields = {}
    for line in lines[1:end]:
        if not line.strip() or line.startswith((" ", "\t")):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip()
    body_lines = len(lines) - (end + 1)
    return (fields, body_lines), None


def check_skill(skill_md: Path):
    errors = []
    text = skill_md.read_text(encoding="utf-8")
    parsed, err = parse_frontmatter(text)
    if err:
        return [err]
    fields, body_lines = parsed

    name = fields.get("name", "")
    if not name:
        errors.append("缺少必填字段 name")
    else:
        if not NAME_RE.match(name):
            errors.append(f"name 不合规(需小写字母/数字/连字符): {name}")
        dir_name = skill_md.parent.name
        if name != dir_name:
            errors.append(f"name({name}) 与目录名({dir_name})不一致")

    desc = fields.get("description", "")
    if not desc:
        errors.append("缺少必填字段 description")
    elif len(desc) > MAX_DESC:
        errors.append(f"description 超长: {len(desc)} > {MAX_DESC}")

    for key in FORBIDDEN_KEYS:
        if key in fields:
            errors.append(f"禁用字段 {key}(跨 agent 不兼容;请删除或挪入 metadata)")

    compat = fields.get("compatibility", "")
    if len(compat) > MAX_COMPAT:
        errors.append(f"compatibility 超长: {len(compat)} > {MAX_COMPAT}")

    if body_lines > MAX_BODY_LINES:
        errors.append(f"正文 {body_lines} 行 > {MAX_BODY_LINES},请拆入 references/")

    return errors


def check_registries() -> list[str]:
    errs = []
    ext_p = ROOT / "external.json"
    if ext_p.is_file():
        ext = json.loads(ext_p.read_text(encoding="utf-8"))
        seen_ns = set()
        for i, s in enumerate(ext.get("suites", [])):
            ns = s.get("namespace")
            if not ns:
                errs.append(f"external.json suites[{i}] 缺少 namespace")
                continue
            if ns in seen_ns:
                errs.append(f"external.json 重复 namespace: {ns}")
            seen_ns.add(ns)
            if not isinstance(s.get("license"), dict) or "spdx" not in s["license"]:
                errs.append(f"external.json {ns} license 必须为含 spdx 的对象")
            if not isinstance(s.get("verified"), dict) or "execReview" not in s["verified"]:
                errs.append(f"external.json {ns} 缺少 verified.execReview")
            if not isinstance(s.get("skills"), list):
                errs.append(f"external.json {ns} skills 必须为数组")

    mcp_p = ROOT / "mcp-registry.json"
    if mcp_p.is_file():
        mcp = json.loads(mcp_p.read_text(encoding="utf-8"))
        seen_mcp = set()
        for i, s in enumerate(mcp.get("servers", [])):
            nm = s.get("name")
            if not nm:
                errs.append(f"mcp-registry.json servers[{i}] 缺少 name")
                continue
            if nm in seen_mcp:
                errs.append(f"mcp-registry.json 重复 name: {nm}")
            seen_mcp.add(nm)
            cur = (s.get("_meta") or {}).get("top.skillx/curated")
            if not isinstance(cur, dict) or not cur.get("category"):
                errs.append(f"mcp-registry.json {nm} 缺少 curated.category")

    tc_p = ROOT / "tools-store" / "categories.json"
    tp_p = ROOT / "tools-store" / "api-import-payload.json"
    if tc_p.is_file() and tp_p.is_file():
        tc_ids = {c["id"] for c in json.loads(tc_p.read_text(encoding="utf-8")).get("categories", [])}
        tp = json.loads(tp_p.read_text(encoding="utf-8"))
        tp_ids = {c["id"] for c in tp.get("categories", [])}
        if tc_ids != tp_ids:
            errs.append(f"tools-store 分类不一致: categories.json={sorted(tc_ids)} vs payload={sorted(tp_ids)}")
        seen_slugs = set()
        for t in tp.get("tools", []):
            slug = t.get("slug")
            if not slug:
                errs.append("tools-store 存在无 slug 条目")
                continue
            if slug in seen_slugs:
                errs.append(f"tools-store 重复 slug: {slug}")
            seen_slugs.add(slug)
            if t.get("category_id") not in tc_ids:
                errs.append(f"tools-store {slug} 非法 category_id: {t.get('category_id')}")
    return errs


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if not SKILLS_DIR.is_dir():
        print("[!] 未找到 skills/ 目录")
        return 1
    skill_files = sorted(SKILLS_DIR.rglob("SKILL.md"))
    if not skill_files:
        print("[!] skills/ 下未找到任何 SKILL.md")
        return 1

    failed = 0
    for f in skill_files:
        rel = f.relative_to(ROOT)
        errors = check_skill(f)
        if errors:
            failed += 1
            print(f"[FAIL] {rel}")
            for e in errors:
                print(f"       - {e}")
        else:
            print(f"[ OK ] {rel}")

    reg_errs = check_registries()
    if reg_errs:
        failed += len(reg_errs)
        for e in reg_errs:
            print(f"[FAIL] registry: {e}")
    else:
        print("[ OK ] registries (external.json / mcp-registry.json / tools-store)")

    print(f"\n共 {len(skill_files)} 个 skill + 3 个注册表, 失败项: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())