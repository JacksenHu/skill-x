#!/usr/bin/env python3
"""生成「安全知识库导航」列表页 dist/kb.html 与每个知识条目的蒸馏详情页 dist/kb/<slug>.html。

数据源: kb-registry.json
复用站内 .card/.chips/.cmd/.copy-btn/.hint-dim 样式与 app.js 的 sxFilter/sxCopy。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOWCASE = ROOT / "showcase"
DIST = SHOWCASE / "dist"
KB_PATH = ROOT / "kb-registry.json"
DETAIL_DIR = DIST / "kb"

sys.path.insert(0, str(SHOWCASE))
from svg_map import mindmap_tree, mmap_html, render_svg  # noqa: E402

CAT_COLORS = {
    "red-team": "pentest",
    "blue-team": "forensics",
    "reverse-engineering": "reverse-engineering",
    "competition": "malware",
}


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def nav(active="kb"):
    items = [
        ("/", "首页", "Home", "index"),
        ("/skills.html", "技能", "Skills", "skills"),
        ("/packages.html", "专家团", "Expert Packs", "packages"),
        ("/mcp.html", "MCP", "MCP", "mcp"),
        ("/plugins.html", "插件", "Plugins", "plugins"),
        ("/tools.html", "工具商店", "Tool Store", "tools"),
        ("/kb.html", "知识库", "Knowledge Base", "kb"),
        ("/api.html", "API", "API", "api"),
        ("/about.html", "关于", "About", "about"),
    ]
    links = ['<a class="brand" href="/">Skill <b>X</b></a>']
    for href, zh, en, key in items:
        cls = 'class="nav active"' if key == active else 'class="nav"'
        links.append(f'<a href="{href}" {cls} data-zh="{zh}" data-en="{en}">{zh}</a>')
    links.append('<button class="lang-btn">EN</button>')
    return f'<nav class="topnav" aria-label="主导航">{"\n  ".join(links)}</nav>'


def head(title, asset_ver=""):
    return f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · Skill X</title>
<link rel="stylesheet" href="/assets/style.css?v={asset_ver}">
</head><body>
<div class="scroll-progress" aria-hidden="true"></div>'''


def footer():
    return ('<footer><a class="back" href="/">← <span data-zh="返回首页" data-en="Home">返回首页</span></a> · '
            'Skill X · <a href="/about.html" data-zh="关于" data-en="About">关于</a></footer>')


def _kb_branches(e, cat_meta):
    cat = e.get("category", "")
    cm = cat_meta.get(cat, {})
    pts = [p.split("：")[0][:36] for p in (e.get("distilled_points") or [])]
    tags = [str(t) for t in (e.get("tags") or [])[:4]]
    return [
        ("定位与来源", [cm.get("name", cat), f"来源 {e.get('source_region', '全网')}", f"平台 {e.get('platform', 'Web')}"]),
        ("蒸馏要点", pts or ["核心攻防与逆向知识蒸馏"]),
        ("标签领域", tags or ["安全研究"]),
        ("AI 接入", [("支持 GitMCP 上下文" if e.get("gitmcp_url") else "Web 知识源直达"), f"热度 {e.get('stars') or '权威'}"]),
    ]


def card(e, cat_meta):
    cat = e.get("category", "")
    cm = cat_meta.get(cat, {})
    slug = e.get("slug", "")
    title = e.get("title", "")
    title_en = e.get("title_en", "")
    region = e.get("source_region", "")
    platform = e.get("platform", "")
    stars = e.get("stars", "")
    summary = e.get("summary", "")
    tags = " ".join(str(t) for t in (e.get("tags") or []))
    search = f"{title} {title_en} {cat} {region} {platform} {tags} {summary}".lower()
    color = CAT_COLORS.get(cat, "dev-workflow")
    detail = f"/kb/{slug}.html"
    gm = e.get("gitmcp_url", "")
    actions = [f'<a class="chip on" href="{esc(e.get("url", "#"))}" target="_blank" rel="noopener noreferrer" data-zh="直达原站" data-en="Open Source">直达原站</a>']
    if gm:
        actions.append(f'<button class="chip copy-btn" data-copy="{esc(gm)}" data-skill="kb:{esc(slug)}" data-zh="复制 GitMCP" data-en="Copy GitMCP">复制 GitMCP</button>')
    return f'''<div class="card cat-{color}" data-search="{esc(search)}" data-category="{esc(cat)}">
  <h3><a href="{esc(detail)}">{esc(title)}</a></h3>
  <div class="en-name">{esc(title_en)}</div>
  <div class="meta">
    <span class="tag cat">{esc(cm.get("name", cat))}</span>
    <span class="tag ok">{esc(region)}</span>
    <span class="tag kind-ext">{esc(platform)}</span>
    {f'<span class="tag dim">{esc(stars)}</span>' if stars else ''}
  </div>
  <p class="hint-dim">{esc(summary)}</p>
  <div class="actions">{"".join(actions)}</div>
</div>'''


def detail_page(e, cat_meta, asset_ver=""):
    cat = e.get("category", "")
    cm = cat_meta.get(cat, {})
    slug = e.get("slug", "")
    title = e.get("title", "")
    title_en = e.get("title_en", "")
    url = e.get("url", "")
    gm = e.get("gitmcp_url", "")
    pts = e.get("distilled_points") or []
    pts_html = "".join(f"<li>{esc(p)}</li>" for p in pts)
    chips = [
        '<a class="chip on" href="/kb.html" data-zh="← 返回知识库导航" data-en="← Back to Knowledge Base">← 返回知识库导航</a>',
        f'<a class="chip" href="{esc(url)}" target="_blank" rel="noopener noreferrer" data-zh="访问原始知识库" data-en="Visit Source">访问原始知识库</a>',
    ]
    if gm:
        chips.append(f'<button class="chip copy-btn" data-copy="{esc(gm)}" data-skill="kb:{esc(slug)}" data-zh="复制 GitMCP 上下文地址" data-en="Copy GitMCP URL">复制 GitMCP 上下文地址</button>')
    rows = [
        f'<tr><th>分类</th><td>{esc(cm.get("name", cat))}</td></tr>',
        f'<tr><th>来源范围</th><td>{esc(e.get("source_region", ""))} · {esc(e.get("platform", ""))}</td></tr>',
        f'<tr><th>原站地址</th><td><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(url)}</a></td></tr>',
    ]
    if gm:
        rows.append(f'<tr><th>GitMCP Context</th><td><code class="inl">{esc(gm)}</code></td></tr>')
    mmap = mmap_html(title, _kb_branches(e, cat_meta), "知识蒸馏导图")
    return f'''{head(title + " · 安全知识库", asset_ver)}
{nav("kb")}
<div class="wrap">
  <h2>{esc(title)} <span class="en-name">{esc(title_en)}</span></h2>
  <div class="meta">
    <span class="tag cat">{esc(cm.get("name", cat))}</span>
    <span class="tag ok">{esc(e.get("source_region", ""))}</span>
    <span class="tag kind-ext">{esc(e.get("platform", ""))}</span>
  </div>
  <p class="desc">{esc(e.get("summary", ""))}</p>
  <div class="chips">{"".join(chips)}</div>
  <h3 data-zh="核心知识蒸馏要点" data-en="Distilled Key Takeaways">核心知识蒸馏要点</h3>
  <ul class="md-body">{pts_html}</ul>
  <table class="api">{"".join(rows)}</table>
  {mmap}
</div>
{footer()}
<script src="/assets/app.js?v={asset_ver}"></script>
</body></html>'''


def list_page(cats, cat_meta, entries, asset_ver=""):
    chips = ['<span class="chip on" data-cat="" data-zh="全部" data-en="All">全部</span>']
    for c in cats:
        chips.append(f'<span class="chip" data-cat="{esc(c["id"])}" data-zh="{esc(c["name"])}" data-en="{esc(c["name_en"])}">{esc(c["name"])}</span>')
    cards = "".join(card(e, cat_meta) for e in entries)
    return f'''{head("安全知识库导航", asset_ver)}
{nav("kb")}
<div class="wrap">
  <h2><span data-zh="安全知识库导航" data-en="Security Knowledge Base">安全知识库导航</span> <span class="n">{len(entries)} 个精选库 · {len(cats)} 大方向</span></h2>
  <p class="hint-dim" data-zh="专门收录并蒸馏全网及外网红队攻防、蓝队狩猎与应急响应、逆向破解工程及红蓝攻防比赛（AWD/AWDP/护网/CTF）核心知识体系；支持一键直达原站或复制 GitMCP 上下文接入 AI Agent。" data-en="Curated & distilled Red Team, Blue Team DFIR, Reverse & Cracking Engineering, and Attack-Defense / CTF competition knowledge bases across domestic and international communities.">专门收录并蒸馏全网及外网红队攻防、蓝队狩猎与应急响应、逆向破解工程及红蓝攻防比赛（AWD/AWDP/护网/CTF）核心知识体系；支持一键直达原站或复制 GitMCP 上下文接入 AI Agent。</p>
  <div class="search"><input id="q" type="search" data-zh="按名称、方向、国内外或关键词筛选知识库…" data-en="Filter knowledge bases by name, category or keyword…" data-attr="placeholder" placeholder="按名称、方向、国内外或关键词筛选知识库…"></div>
  <div class="chips">{"".join(chips)}</div>
  <div class="grid">{cards}</div>
  <div id="empty" class="empty hidden" data-zh="没有匹配的知识库" data-en="No matching knowledge base">没有匹配的知识库</div>
</div>
{footer()}
<script src="/assets/app.js?v={asset_ver}"></script>
</body></html>'''


def main(asset_ver=""):
    if not KB_PATH.is_file():
        return 0
    doc = json.loads(KB_PATH.read_text(encoding="utf-8"))
    cats = doc.get("categories", [])
    cat_meta = {c["id"]: c for c in cats}
    entries = doc.get("entries", [])
    DETAIL_DIR.mkdir(parents=True, exist_ok=True)
    mmap_dir = DIST / "mindmaps"
    mmap_dir.mkdir(parents=True, exist_ok=True)
    valid_slugs = set()
    for e in entries:
        slug = e.get("slug")
        if not slug:
            continue
        valid_slugs.add(slug)
        (DETAIL_DIR / f"{slug}.html").write_text(detail_page(e, cat_meta, asset_ver), encoding="utf-8")
        (mmap_dir / f"kb-{slug}.svg").write_text(render_svg(mindmap_tree(e.get("title", ""), _kb_branches(e, cat_meta)), "知识蒸馏导图"), encoding="utf-8")
    for f in DETAIL_DIR.glob("*.html"):
        if f.stem not in valid_slugs:
            f.unlink()
    (DIST / "kb.html").write_text(list_page(cats, cat_meta, entries, asset_ver), encoding="utf-8")
    print(f"[+] kb.html 生成:{len(entries)} 知识库 / {len(cats)} 类;详情页 {len(valid_slugs)} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())