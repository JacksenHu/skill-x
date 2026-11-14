#!/usr/bin/env python3
"""Nuclei MCP server —— 把 nuclei 封装成可被 AI 调用的模板化漏洞扫描工具。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("nuclei")
TARGET_RE = re.compile(r"^(https?://)?[A-Za-z0-9._:\[\]-]+(?:/[^\s]*)?$")
TAG_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
ALLOWED_SEV = {"info", "low", "medium", "high", "critical", "unknown"}


def _bin() -> str:
    path = shutil.which("nuclei")
    if not path:
        raise RuntimeError("nuclei 未安装：https://github.com/projectdiscovery/nuclei")
    return path


def _build_command(target: str, tags: list[str] | None, severity: list[str] | None) -> list[str]:
    # Nuclei v3+ 使用 -jsonl（旧版 -json 已移除）
    cmd = [_bin(), "-u", target, "-jsonl", "-silent"]
    if tags:
        clean_tags = [t.strip() for t in tags if TAG_RE.fullmatch(t.strip())]
        if clean_tags:
            cmd += ["-tags", ",".join(clean_tags)]
    if severity:
        clean_sev = [s.strip().lower() for s in severity if s.strip().lower() in ALLOWED_SEV]
        if clean_sev:
            cmd += ["-severity", ",".join(clean_sev)]
    return cmd


def _parse(stdout: str) -> list[dict]:
    findings: list[dict] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        info = rec.get("info") or {}
        findings.append(
            {
                "template_id": rec.get("template-id") or rec.get("templateID"),
                "name": info.get("name"),
                "severity": info.get("severity"),
                "matched_at": rec.get("matched-at") or rec.get("matched"),
                "type": rec.get("type"),
                "host": rec.get("host"),
            }
        )
    return findings


@mcp.tool()
def scan_target(
    target: str,
    tags: list[str] | None = None,
    severity: list[str] | None = None,
) -> str:
    """对单个目标执行 nuclei 模板化漏洞扫描，返回结构化 findings。"""
    target = (target or "").strip()
    if not target or target.startswith("-") or not TARGET_RE.fullmatch(target):
        raise ValueError("target 必须是合法的单个 URL 或 host（禁止以 - 开头）")

    proc = subprocess.run(
        _build_command(target, tags, severity),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"nuclei 退出码 {proc.returncode}: {proc.stderr.strip()}")

    findings = _parse(proc.stdout)
    return json.dumps(
        {"target": target, "count": len(findings), "findings": findings},
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run()
