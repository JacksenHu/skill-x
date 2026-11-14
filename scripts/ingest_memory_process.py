#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""收录「双机内存与映像隐藏」方向项目(分类 memory-process)。

白名单人工核验,中文简介手工撰写;逐个调 GitHub API 复核后写入工具商店。
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_k, None)

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
TODAY = time.strftime("%Y-%m-%d")
TOKEN = os.environ.get("GH_TOKEN", "")
PAYLOAD = ROOT / "tools-store" / "api-import-payload.json"
CAT = "memory-process"
LICENSE_OK = {"MIT", "Apache-2.0", "GPL-2.0", "GPL-3.0", "AGPL-3.0", "BSD-2-Clause",
              "BSD-3-Clause", "MPL-2.0", "ISC", "Unlicense", "EUPL-1.2", "NOASSERTION", "UNKNOWN"}

# (full_name, name_zh, summary)
PICKS = [
    ("ufrisk/pcileech", "DMA 内存访问",
     "PCILeech:DMA 硬件直连内存读写框架,通过 PCIe 设备绕过操作系统直接访问物理内存,用于内存取证与底层分析。"),
    ("ufrisk/MemProcFS", "内存文件系统",
     "MemProcFS:把物理内存映射为文件系统,支持进程/模块/句柄枚举与内存转储,DMA 场景下的核心分析组件。"),
    ("ufrisk/pcileech-fpga", "DMA FPGA 固件",
     "PCILeech FPGA:配套 DMA 设备的 FPGA 固件模块集,覆盖多种板卡与接口形态。"),
    ("Tokeii0/LovelyMem", "内存取证可视化",
     "LovelyMem:基于 MemProcFS 与 Volatility 的可视化内存取证工具,图形化浏览进程、模块与转储结果。"),
    ("kyleavery/AceLdr", "内存扫描规避",
     "AceLdr:Cobalt Strike UDRL,针对内存扫描器做载荷布局与特征规避,研究内存检测对抗的参考实现。"),
    ("Gbps/gbhv", "EPT 钩子虚拟机",
     "gbhv:精简 x86-64 VT-x Hypervisor,演示 EPT Hook 与内存访问拦截,用于虚拟化层监控研究。"),
    ("noahware/hyper-reV", "内存自省虚拟机",
     "hyper-reV:面向内存自省与逆向的 Hypervisor 项目,提供受控内存视图与断点能力。"),
    ("Metick/DMALibrary", "DMA 开发库",
     "DMALibrary:面向 DMA 开发者的 C 库,封装设备枚举、内存读写与进程模块解析。"),
    ("Idov31/Cronos", "睡眠混淆",
     "Cronos:利用等待链与计时器实现的睡眠混淆技术 PoC,研究内存扫描窗口规避。"),
    ("btbd/umap", "驱动手动映射",
     "umap:UEFI Bootkit,在启动阶段完成驱动手动映射,绕过常规驱动加载校验。"),
    ("TheCruZ/Simple-Manual-Map-Injector", "手动映射注入",
     "Simple Manual Map Injector:x86/x64 DLL 手动映射注入器,不经过 LoadLibrary,演示映像自加载流程。"),
    ("TheCruZ/EFI_Driver_Access", "EFI 驱动加载",
     "EFI Driver Access:通过 UEFI 运行时服务加载驱动的示例工程,研究启动期驱动加载路径。"),
    ("SamuelTulach/memhv", "AMD-V 内存自省",
     "memhv:极简 AMD-V/SVM Hypervisor,提供内存自省能力,用于虚拟化层内存观察。"),
    ("sercanarga/PCILeechGen", "DMA 固件生成",
     "PCILeechGen:为 PCILeech 生成定制 FPGA 固件的工具链。"),
    ("VollRagm/KernelBypassSharp", "内核读写驱动",
     "KernelBypassSharp:C# 内核态驱动示例,演示跨进程内存读写与内核交互。"),
    ("YouNeverKnow00/Kernelmode-DLL-Injector", "内核注入器",
     "Kernelmode DLL Injector:内核态 DLL 注入器,支持手动映射,研究内核注入链路。"),
    ("momo5502/hypervisor", "VT-x EPT 监控",
     "momo5502/hypervisor:Intel VT-x Type-2 Hypervisor,演示 EPT Hook 与内存访问监控。"),
    ("IntelSDM/RustDMACheat", "DMA 读写示例",
     "RustDMACheat:Rust 实现的 DMA 内存读写示例,演示设备侧内存访问流程。"),
    ("JasonYANG170/WinProcessHide", "进程隐藏",
     "WinProcessHide:Windows 10/11 应用与进程隐藏工具,无需注入 DLL,研究进程枚举对抗。"),
    ("ekknod/pcileech-wifi", "无线网卡 DMA",
     "pcileech-wifi:在 PCILeech FPGA 上模拟无线网卡设备的固件工程。"),
    ("Cr4sh/s6_pcie_microblaze", "PCIe 硬件工具链",
     "s6_pcie_microblaze:面向 Xilinx SP605 的 PCIe 硬件实验工具链,用于 DMA 设备开发。"),
    ("LETHAL-FORENSICS/MemProcFS-Analyzer", "内存取证分析",
     "MemProcFS-Analyzer:基于 MemProcFS 的自动化内存取证分析器,批量提取进程与痕迹。"),
    ("ShaneK2/inVtero.net", "高速内存取证",
     "inVtero.net:高速内存取证框架,支持物理内存解析与虚拟地址重建。"),
]


def gh(path):
    h = {"User-Agent": "skillx-ingest/1.0", "Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request("https://api.github.com" + path, headers=h)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 502, 503):
                time.sleep(5 * (attempt + 1))
                continue
            return e.code, {}
        except Exception:  # noqa: BLE001
            time.sleep(3)
    return 0, {}


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main():
    payload = json.loads(PAYLOAD.read_text(encoding="utf-8"))
    have = {(t.get("repo") or "").split("/")[-1].lower() for t in payload["tools"]}
    have_slug = {t.get("slug") for t in payload["tools"]}
    added = 0
    for full_name, name_zh, summary in PICKS:
        st, j = gh("/repos/" + full_name)
        if st != 200:
            print("SKIP %-42s HTTP %s" % (full_name, st))
            continue
        lic = ((j.get("license") or {}).get("spdx_id") or "UNKNOWN")
        if j.get("archived") or lic not in LICENSE_OK:
            print("SKIP %-42s archived=%s license=%s" % (full_name, j.get("archived"), lic))
            continue
        repo = full_name.split("/", 1)[1]
        sl = slugify(repo)
        if sl in have_slug or repo.lower() in have:
            print("SKIP %-42s duplicate" % full_name)
            continue
        payload["tools"].append({
            "slug": sl,
            "name": repo,
            "name_zh": name_zh,
            "category_id": CAT,
            "summary": summary,
            "description": summary,
            "detail_url": "/tools/%s.html" % sl,
            "repo": full_name,
            "docs_url": "https://github.com/" + full_name,
            "deploy": {
                "method": "source",
                "command": "git clone https://github.com/%s && cd %s" % (full_name, repo),
                "compose_file": None,
                "image": None,
            },
            "ports": [],
            "default_port": None,
            "form": "cli",
            "credentials": [],
            "gitmcp": {"enabled": True, "url": "https://gitmcp.io/" + full_name},
            "labels": [CAT, "dma", "memory", "hiding"],
            "upstream": {
                "lastCheck": TODAY,
                "alive": True,
                "stars": j.get("stargazers_count"),
                "pushedAt": (j.get("pushed_at") or "")[:19] + "Z",
                "license": lic,
            },
        })
        have_slug.add(sl)
        have.add(repo.lower())
        added += 1
        print("OK   %-42s ★%-6d %s" % (full_name, j.get("stargazers_count") or 0, lic))
        time.sleep(0.6)

    PAYLOAD.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n新增 %d 条,工具总数 %d" % (added, len(payload["tools"])))


if __name__ == "__main__":
    main()
