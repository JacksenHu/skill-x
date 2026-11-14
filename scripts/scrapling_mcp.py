#!/usr/bin/env python3
"""Minimal MCP (streamable HTTP) client for the Scrapling cloud platform.

Usage:
  SCRAPLING_URL=https://... SCRAPLING_TOKEN=... python scrapling_mcp.py call <tool_name> [json_args]
  SCRAPLING_URL=https://... SCRAPLING_TOKEN=... python scrapling_mcp.py tools
"""
import json
import os
import sys
import urllib.request

URL = os.environ.get("SCRAPLING_URL", "").strip()
TOKEN = os.environ.get("SCRAPLING_TOKEN", "").strip()


def _require_cfg():
    if not URL or not TOKEN:
        raise SystemExit("Missing SCRAPLING_URL or SCRAPLING_TOKEN environment variable.")


def post(body, session=None):
    _require_cfg()
    headers = {
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if session:
        headers["mcp-session-id"] = session
    req = urllib.request.Request(URL, data=body.encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.headers, r.read().decode("utf-8", "replace")


def open_session():
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "skillx", "version": "1.0"}}})
    h, _ = post(body)
    sid = h.get("mcp-session-id") or h.get("Mcp-Session-Id")
    notif = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
    try:
        post(notif, session=sid)
    except Exception:
        pass
    return sid


def extract_result(text):
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        try:
            obj = json.loads(payload)
        except Exception:
            continue
        if "result" in obj:
            return obj["result"]
        if "error" in obj:
            raise RuntimeError(json.dumps(obj["error"], ensure_ascii=False))
    raise RuntimeError("no result line in response")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "tools"
    sid = open_session()
    if cmd == "tools":
        body = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        h, text = post(body, session=sid)
        res = extract_result(text)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    if cmd == "call":
        name = sys.argv[2]
        args = {}
        if len(sys.argv) > 3 and sys.argv[3].strip():
            args = json.loads(sys.argv[3])
        body = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                           "params": {"name": name, "arguments": args}})
        h, text = post(body, session=sid)
        res = extract_result(text)
        if isinstance(res, dict):
            sc = res.get("structuredContent")
            if isinstance(sc, dict) and "result" in sc:
                print(sc["result"])
                return
            content = res.get("content")
            if isinstance(content, list) and content and isinstance(content[0], dict):
                t = content[0].get("text")
                if t:
                    print(t)
                    return
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    print(__doc__)


if __name__ == "__main__":
    main()
