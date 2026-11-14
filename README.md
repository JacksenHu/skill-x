# Skill X

面向所有 AI Agent 的红队攻防、蓝队狩猎取证与逆向破解工程一体化技能、MCP 与安全工具库，遵循 [Agent Skills 开放规范](https://agentskills.io) 与官方 MCP Registry `server.json` 标准。

- **公开免凭据分发**：任何 Agent 可直接通过 `npx skills add JacksenHu/skill-x` 安装本站技能与专家团
- **全 Agent 兼容**：严格使用 Agent Skills 基础规范字段，兼容 Claude Code、Codex、Cursor、Copilot、Gemini CLI 等 80+ 客户端
- **多开源平台全量覆盖**：跨 **GitHub、GitLab、Codeberg、Gitee、npm、PyPI、官方 MCP Registry、VS Code / JADX 插件市场** 持续收录与四坑审查：
  - **本站核心技能**：110 个（覆盖二进制/APK/固件/JS 逆向、红队渗透与 AD/云攻防、恶意样本与内存取证、工程验证纪律）
  - **社区精选套件**：31 个过审开源套件（精选 1,850+ 个安全与逆向技能，100% 中文双语与多分支结构导图）
  - **MCP 服务与插件**：125 个过审条目（108 个 MCP Server + 17 个 IDE/逆向插件，含完整工具列表与接入配置描述符）
  - **安全工具商店**：322 个开源工具，覆盖 11 大领域（逆向与破解工程 / 红队攻防与后渗透 / 蓝队取证与狩猎 / 网络与工程防御 / 侦察测绘 / 漏洞扫描 / 蜜罐与防守 / 威胁情报 / 内网与隧道 / 靶场实验 / 双机内存与映像隐藏）
  - **专家团（Expert Packs）**：14 个带人设的跨全站资源（技能 + MCP + 工具 + 知识库）编排团队（红队裂空、逆向深潜、脱壳密枢、蓝队苍盾、移动固件幽影、样本溯源等）

## 快速安装

```bash
# 列出本站全部核心技能与专家团
npx skills add JacksenHu/skill-x --list

# 安装指定逆向 / 红队 / 蓝队核心技能
npx skills add JacksenHu/skill-x --skill binary-reverse-engineering
npx skills add JacksenHu/skill-x --skill pentest-methodology
npx skills add JacksenHu/skill-x --skill memory-forensics

# 安装带人设编排的专家团（自动引导安装成员技能与 MCP）
npx skills add JacksenHu/skill-x --skill pack-abyss-deep-reverse
npx skills add JacksenHu/skill-x --skill pack-aegis-blueteam
npx skills add JacksenHu/skill-x --skill pack-phantom-firmware
```

## 目录结构

```text
skills/<skill-name>/     # 本站 110 个核心技能 + 14 个专家团 meta-skill(含可选纯标准库 scripts/)
tools-store/             # 安全工具商店数据源(322 工具 / 11 分类) + Docker Compose 模板 + 4 个自研 stdio MCP
showcase/                # 零依赖静态站构建器(build_index.py / svg_map.py / apidocs.py / i18n-*.json / mindmaps/)
api/                     # 零依赖后端(server.py: 统计、多实体智能推荐、/dl 多平台代理重打包、/v0 MCP & Packs 注册表)
scripts/                 # 校验(validate)、AST 安全审计(audit_skill)、多平台收录(ingest / mcp_ingest / pack_ingest)、探活(link_check)
deploy/                  # Nginx 严格 CSP 配置、SSH 原子发布脚本与宝塔 API 同步工具
external.json            # 社区技能套件注册表
mcp-registry.json        # MCP Server 与 Agent 插件统一注册表(官方 server.json 标准)
packs.json               # 12 个专家团注册表与成员解析状态
```

## 代表专家团（Expert Packs）

| 专家团 | 方向与人设 | 核心编排能力 | 安装命令 |
|---|---|---|---|
| **深潜 Abyss** | 二进制解剖师 | 分诊脱壳 → 静态拆解 → 协议与算法重建 → 可复现验证 | `npx skills add JacksenHu/skill-x --skill pack-abyss-deep-reverse` |
| **幽影 Phantom** | 移动与固件逆向主理人 | APK/固件解包 → JADX+原生 SO 反编译 → Frida/GDB 动态联调 | `npx skills add JacksenHu/skill-x --skill pack-phantom-firmware` |
| **密枢 Cipher** | 脱壳与混淆对抗专家 | IDA/Ghidra/Radare2 联合静态分析 + x64dbg 动态寻址 OEP | `npx skills add JacksenHu/skill-x --skill pack-cipher-unpack` |
| **裂空 Rift** | 证据驱动渗透主理人 | Web/API/OAuth/云原生/AD 矩阵化验证与安全加固闭环 | `npx skills add JacksenHu/skill-x --skill pack-rift-pentest` |
| **苍盾 Aegis** | 蓝队狩猎与应急主理人 | Wazuh SIEM 告警分诊 → 内存与 PCAP 流量取证 → Sigma 规则验证 | `npx skills add JacksenHu/skill-x --skill pack-aegis-blueteam` |
| **溯源 Trace** | 恶意样本溯源分析师 | 样本脱壳与配置提取 → 进程内存取证 → C2 解码与 YARA/IOC 产出 | `npx skills add JacksenHu/skill-x --skill pack-trace-malware` |

## 质量与安全门禁

```bash
python scripts/validate.py               # 校验全部 SKILL.md 规范与三大注册表契约
python scripts/audit_skill.py --check    # AST 级 8 项静态安全审计与漂移检测
python scripts/pack_ingest.py --check    # 校验全部专家团成员可解析性与剧本同步
python scripts/sync_api_registry.py --check # 校验 /dl 代理下载白名单同步
python showcase/build_index.py           # 增量构建全站 2500+ 页 + 泄露断言 + CSP 零内联校验
```

## 参与贡献

见 [CONTRIBUTING.md](CONTRIBUTING.md)、[《SKILL.md 编写规范》](docs/skill-authoring-guide.md) 与各品类接入 SOP（[技能套件](docs/onboarding-pipeline.md) / [MCP](docs/mcp-onboarding-pipeline.md) / [插件](docs/plugin-onboarding-pipeline.md) / [专家团](docs/pack-onboarding-pipeline.md)）。
