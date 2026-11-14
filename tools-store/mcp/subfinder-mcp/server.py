#!/usr/bin/env python3
"""Subfinder MCP server —— 把 subfinder 封装成可被 AI 调用的 MCP 工具。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("subfinder")
DOMAIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")


def _bin() -> str:
    path = shutil.which("subfinder")
    if not path:
        raise RuntimeError("subfinder 未安装。请先安装：https://github.com/projectdiscovery/subfinder")
    return path


def _build_command(domain: str, silent: bool) -> list[str]:
    cmd = [_bin(), "-d", domain, "-oJ"]
    if silent:
        cmd.append("-silent")
    return cmd


def _parse(stdout: str) -> list[str]:
    hosts: set[str] = set()
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
            host = rec.get("host") or rec.get("subdomain")
            if host:
                hosts.add(str(host))
        except json.JSONDecodeError:
            hosts.add(line)
    return sorted(hosts)


@mcp.tool()
def enumerate_subdomains(domain: str, silent: bool = True) -> str:
    """对指定根域名做被动子域名枚举，返回去重后的子域名列表（JSON）。"""
    domain = (domain or "").strip().lower()
    if not domain or domain.startswith("-") or not DOMAIN_RE.fullmatch(domain):
        raise ValueError("domain 必须是合法根域名，例如 example.com")

    proc = subprocess.run(
        _build_command(domain, silent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"subfinder 退出码 {proc.returncode}: {proc.stderr.strip()}")

    hosts = _parse(proc.stdout)
    return json.dumps(
        {"domain": domain, "count": len(hosts), "subdomains": hosts},
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run()
