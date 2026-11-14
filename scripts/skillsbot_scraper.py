#!/usr/bin/env python3
"""Crawl a SkillsBot category via its JSON API and save clean records.

Usage:
  python scripts/skillsbot_scraper.py <category_id> <out.json> [--limit N]
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://www.skillsbot.cn/skillv3/api/github/file/category/{cat}/page/{page}"


def http_get_json(url, timeout=20):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        return 1
    cat = args[0]
    out = Path(args[1])
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    first = http_get_json(BASE.format(cat=cat, page=1) + "?limit=12&type=1")
    if first.get("code") != 20000:
        print("[!] first page error:", first)
        return 1
    data0 = first.get("data") or {}
    total = data0.get("total")
    pages = data0.get("pages") or 1
    print(f"[*] category={cat} total={total} pages={pages}")

    seen = {}
    def key_of(r):
        return r.get("id") if r.get("id") is not None else ("name:" + str(r.get("enName") or r.get("name") or ""))
    def add_records(records):
        for r in records or []:
            seen[key_of(r)] = r

    add_records(data0.get("records"))
    for p in range(2, int(pages) + 1):
        if limit is not None and len(seen) >= limit:
            break
        url = BASE.format(cat=cat, page=p) + "?limit=12&type=1"
        for attempt in range(3):
            try:
                resp = http_get_json(url)
                if resp.get("code") == 20000:
                    recs = (resp.get("data") or {}).get("records") or []
                    add_records(recs)
                    print(f"[+] page {p}/{pages}: +{len(recs)} (unique {len(seen)})")
                    break
                print(f"[!] page {p} code={resp.get('code')} msg={resp.get('msg')}")
                break
            except Exception as e:  # noqa: BLE001
                print(f"[!] page {p} attempt {attempt+1} error: {e}")
                time.sleep(1.0 * (attempt + 1))
        time.sleep(0.3)

    out.parent.mkdir(parents=True, exist_ok=True)
    data = sorted(seen.values(), key=lambda x: str(x.get("id") or "") + str(x.get("enName") or x.get("name") or ""))
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[+] saved {len(data)} skills -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
