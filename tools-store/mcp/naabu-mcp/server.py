#!/usr/bin/env python3
"""Naabu MCP server —— 把 naabu 封装成可被 AI 调用的端口扫描工具。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("naabu")
HOST_RE = re.compile(r"^[A-Za-z0-9._:\[\]-]{1,253}$")
TOP_PORTS_OK = {"full", "100", "1000"}


def _bin() -> str:
    path = shutil.which("naabu")
    if not path:
        raise RuntimeError("naabu 未安装：https://github.com/projectdiscovery/naabu")
    return path


def _build_command(host: str, top_ports: str | None) -> list[str]:
    cmd = [_bin(), "-host", host, "-json", "-silent"]
    if top_ports:
        tp = top_ports.strip()
        if tp not in TOP_PORTS_OK and not tp.isdigit():
            raise ValueError("top_ports 仅允许 100 / 1000 / full 或正整数")
        cmd += ["-top-ports", tp]
    return cmd


def _parse(stdout: str) -> list[dict]:
    ports: list[dict] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        ports.append({"port": rec.get("port"), "ip": rec.get("ip"), "host": rec.get("host"), "protocol": rec.get("protocol", "tcp")})
    return ports


@mcp.tool()
def scan_ports(host: str, top_ports: str | None = "100") -> str:
    """对目标主机执行端口扫描，返回开放端口列表（JSON）。"""
    host = (host or "").strip()
    if not host or host.startswith("-") or not HOST_RE.fullmatch(host):
        raise ValueError("host 必须是合法域名或 IP（禁止以 - 开头）")

    proc = subprocess.run(
        _build_command(host, top_ports),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"naabu 退出码 {proc.returncode}: {proc.stderr.strip()}")

    ports = _parse(proc.stdout)
    return json.dumps({"host": host, "count": len(ports), "ports": ports}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
