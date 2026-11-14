#!/usr/bin/env python3
"""FFuf MCP server —— 把 ffuf 封装成可被 AI 调用的目录/参数模糊测试工具。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("ffuf")
URL_RE = re.compile(r"^https?://[^\s]+$")
CODES_RE = re.compile(r"^[0-9,-]+$")
EXT_RE = re.compile(r"^[A-Za-z0-9.,_-]+$")


def _bin() -> str:
    path = shutil.which("ffuf")
    if not path:
        raise RuntimeError("ffuf 未安装：https://github.com/ffuf/ffuf")
    return path


def _build_command(
    url: str,
    wordlist: str,
    match_codes: str | None,
    filter_codes: str | None,
    extensions: str | None,
) -> list[str]:
    cmd = [_bin(), "-u", url, "-w", wordlist, "-json", "-silent"]
    if match_codes:
        if not CODES_RE.fullmatch(match_codes.strip()):
            raise ValueError("match_codes 格式非法")
        cmd += ["-mc", match_codes.strip()]
    if filter_codes:
        if not CODES_RE.fullmatch(filter_codes.strip()):
            raise ValueError("filter_codes 格式非法")
        cmd += ["-fc", filter_codes.strip()]
    if extensions:
        if not EXT_RE.fullmatch(extensions.strip()) or extensions.strip().startswith("-"):
            raise ValueError("extensions 格式非法")
        cmd += ["-e", extensions.strip()]
    return cmd


def _parse(stdout: str) -> list[dict]:
    results: list[dict] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        results.append(
            {
                "url": rec.get("url"),
                "status": rec.get("status"),
                "length": rec.get("length"),
                "words": rec.get("words"),
                "lines": rec.get("lines"),
                "host": rec.get("host"),
            }
        )
    return results


@mcp.tool()
def fuzz(
    url: str,
    wordlist: str,
    match_codes: str | None = "200,204,301,302,307,401,403",
    filter_codes: str | None = None,
    extensions: str | None = None,
) -> str:
    """对目标 URL 做目录/文件模糊测试（URL 中需包含 FUZZ 占位符）。"""
    url = (url or "").strip()
    wordlist = (wordlist or "").strip()
    if "FUZZ" not in url or not URL_RE.fullmatch(url):
        raise ValueError("url 必须是含 FUZZ 占位符的 http(s) URL")
    if not wordlist or wordlist.startswith("-") or not Path(wordlist).is_file():
        raise ValueError("wordlist 必须是本机已存在的字典文件路径")

    proc = subprocess.run(
        _build_command(url, wordlist, match_codes, filter_codes, extensions),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffuf 退出码 {proc.returncode}: {proc.stderr.strip()}")

    results = _parse(proc.stdout)
    return json.dumps(
        {"url": url, "count": len(results), "results": results},
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run()
