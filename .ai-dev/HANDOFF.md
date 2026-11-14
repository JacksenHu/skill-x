# HANDOFF — 工作记忆(新会话只读 START_HERE + 本文件即可接续)

- 更新时间:2026-11-15
- 当前主线:全仓代码/架构/数据缺陷审查修复闭环 + 多开源平台(GitHub / GitLab / Codeberg / Gitee / npm / PyPI / 官方 MCP Registry)红队、蓝队、逆向破解工程全品类扩充收录。

## 当前状态(可验证)

- 规模基线(2026-11-15 构建实测):
  - **本站核心技能**:110 个(`skills/*/SKILL.md`)
  - **专家团(Expert Packs)**:14 个(新增「赤刃 Red Adversary」与「天盾 Sentinel」,全部 14 团均已跨全站五大资源[本站技能/社区技能/MCP/工具商店/知识库]全量升级,0 降级)
  - **社区精选套件**:`external.json` 登记 35 个套件(过审上线 31 个套件,精选技能 1,850+ 个,100% 中文双语与多分支套件导图覆盖)
  - **MCP 服务与插件**:`mcp-registry.json` 共 125 个过审条目(108 MCP + 17 插件,100% 补齐 `tools` / `useCases` / `tags`)
  - **安全工具商店**:`tools-store/api-import-payload.json` 共 322 个工具 / 11 大分类(涵盖 GitHub / GitLab / Codeberg / Gitee 四大代码托管平台,全量独立详情页 + 五分支 SVG 导图)
  - **安全知识库导航**:`kb-registry.json` + `/kb.html` 收录蒸馏 20 个国内外红队/蓝队/逆向破解/红蓝攻防比赛(AWD/AWDP/护网/CTF)知识库
  - **整站产物**:2,505 个 HTML 页 + 469 个独立 SVG 思维导图;CSP 内联 `style=` = 0、内联 `<script>` = 0、死链/断图 = 0、全站导航 100% 含 `/tools.html`。
- 校验全绿:`validate.py`(122 skill + 3 注册表 0 失败)、`audit_skill.py --check`、`pack_ingest.py --check`、`sync_api_registry.py --check`、`verify_dl_repack.py` 全部 exit 0。

## 本轮完成的修复与收录(2026-11-15)

1. **核心 Bug 与安全缺陷修复**:
   - 修复 `external.json` 尾部 3 个无 `namespace` 残缺条目导致的 `audit_skill.py` 与 `link_check.py` `KeyError: 'namespace'` 崩溃,并补入 `validate.py` 注册表契约门禁。
   - 修复详情页头像相对路径 `assets/avatars/icon-default.svg` 在 `/skills/*.html` 与 `/mcp/*.html` 下 1,755 页全部 404 断图的问题,并移除 `style="width:44px;height:44px"` 改用 `.avatar-sm` 彻底消除 1,755 处严格 CSP 违规。
   - 修复全站 1,798 个子页面顶部导航栏缺失「工具商店」(`/tools.html`)入口、列表页 `<h2>` 切英文吞掉 `<span class="n">` 计数、筛选无结果缺少 `#empty` 占位、`.cat-ai-media`/`.cat-memory-process` CSS 缺失以及 `APP_JS` `renderRecs` 未转义 HTML(DOM 注入隐患)与 `<4` 字中文词无法触发自动推荐的问题。
   - 修复 `api/server.py`:新增 `registry.json`/`mcp-registry.json`/`packs.json` 按 `mtime` 零停机热加载;`_rate` 限流字典加线程锁与过期驱逐防内存泄漏;`mcp_install_descriptor` 不再用 `gitmcp.io` 覆盖真实 `npx`/`uvx` `copyConfig` 并支持 `named` 参数;`recommend()` 同时召回技能/专家团/MCP/工具;`/dl/` 支持 GitHub/GitLab/Codeberg 多平台归档拉取、路径穿越防护与原子写缓存。
   - 修复 `tools-store/mcp/*` 四个自研 MCP(`nuclei-mcp` `-json` 升为 Nuclei v3 `-jsonl`、全量防 `-flag` 参数注入与显式 UTF-8 解码),并同步至 `../security-tool-store`。
   - 性能优化:`build_index.py` 预编译 `leak_assert` 正则并将 `src_all` 哈希提至循环外,单次构建耗时由 210s+ 降至 ~27s;修复 `audit_skill.py` 无变更时保留 `generatedAt` 消除每日空提交噪音。
2. **多平台红队 / 蓝队 / 逆向破解工程收录**:
   - **技能套件**:完整拉取并过审 `trailofbits/skills`、`uphiago/recon-skills`、`SeaOf0/dsh-redteam-model`、`AgentFlocks/flocks`(蓝队 EDR/NDR/XDR)、`briiirussell/cybersecurity-skills`、`hypnguyen1209/offensive-claude`、`SimoneAvogadro/android-reverse-engineering-skill`、`Fausto-404/ai-mobile-reverse-skills`、`notnameuse/embedded-debug-skill`、`rancy777/reu` 等 17 个新增/补审套件;补齐 `brucesongs/kali-claw` 139 个技能中文翻译与分类,补齐全部 23 张缺失套件导图。
   - **MCP 与插件**:新增 32 个(JADX-AI、x64dbg、LISA/LLDB、GDB、BinaryNinja、Ceasta、Anything-Analyzer、GhidraLens、MCP-Kali、AgentHound、LazyOwn C2、Caido、BloodHound、Ludus、OWASP ZAP、Semgrep 官方 PyPI、Wazuh SIEM×2、Wireshark PCAP、MCPSnoop、ATR、rsigma、Aqua Trivy、Snyk DAST、GuardBee×2、Cerno),并为原有 92 个条目回填 `tools`/`useCases`/`tags`。
   - **工具商店**:新增 `reverse-engineering`/`pentest`/`forensics` 三大分类(8→11 类),剔除 6 个非安全误抓项目,回填 110 条中文摘要,新增 75 个跨 GitHub / GitLab(`exploitdb`/`wireshark`/`kali-nethunter`/`pcf`/`apparmor`/`cryptsetup`/`gnutls`) / Codeberg(`dnscap`/`pot`) / Gitee(`kunpengsecl`/`openharmony-security`)的旗舰逆向破解、红队 C2/AD 与蓝队 DFIR/SIEM/SOAR 工具(总数 322)。

## 下一步(有序)

1. 推送本次提交至 `origin main`,并在 GitHub Actions 触发 `deploy` workflow(或本地执行 `BT_API_SK=... python deploy/sync.py --api --reload`)上线。
2. 部署后按 `conventions.md` 抽查线上新条目详情页(`/tools/ghidra.html`、`/tools/wazuh.html`、`/mcp/io.github.gensecaihq--wazuh-mcp-server.html`、`/packages/aegis-blueteam.html`)确认导图与 `/v0/categories`、`/api/recommend` 返回一致。
3. 可选清理:工作区 `scripts/` 下已被 `.gitignore` 忽略的历史临时脚本(`_tmp_*.py`/`_fix_*.py`/`_patch*.py`)与根目录 `.bak` 备份文件可在确认无需参考后物理删除。

## 约束(别违反)

- 页面零内联 style / 零内联脚本(严格 CSP:`validate.yml` 已加构建期门禁)。
- SKILL.md 正文不得进任何页面产物(`leak_assert` 强制拦截)。
- 凭据(api_sk / PAT / SSH 私钥)永不落盘入库。
- 历史记录已归档至 `.ai-dev/archive/HANDOFF-2026-09-to-10.md`。
