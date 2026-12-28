# Mihomo Native

[![CI](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml/badge.svg)](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Mihomo](https://img.shields.io/badge/Mihomo-%3E%3D%201.19.33-brightgreen)](https://github.com/MetaCubeX/mihomo/releases)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-8A2BE2)](./skills/mihomo/SKILL.md)

**简体中文** | [English](./README.en.md)

**让 Agent 更懂 Mihomo，让 Mihomo 更适合 Agent。**

让 AI 帮你配置代理、切换节点、排查网络问题：你可以只安装 **Mihomo Skill** 让 Agent 协作管理现有的 Clash Verge Rev / Clash Party / FlClash / OpenClash，也可以通过 [`AGENTS.md`](./AGENTS.md) 让 Coding Agent 部署独立于桌面 GUI 的**原生 Mihomo 系统服务 + Zashboard**——开机自动运行、订阅与规则自动更新，日常无需打开客户端，也无需 AI 常驻。

## 两个入口，按需选择

### 入口 A：仅安装 Mihomo Skill（保留现有客户端）

如果你正在使用 **Clash Verge Rev、Clash Party (Mihomo Party)、FlClash 或 OpenClash**，可以直接安装本仓库内置的 [`skills/mihomo/SKILL.md`](./skills/mihomo/SKILL.md)，让具备本机终端访问能力的 Claude Code / Codex / Gemini CLI 等 Agent 具备精准的 Mihomo 排障与控制能力：

```bash
npx skills add Starfie1d1272/mihomo-native --skill mihomo -g
```

> 不使用 Node.js 时，将完整的 [`skills/mihomo/`](./skills/mihomo/) 目录（含 `SKILL.md`、`scripts/` 与 `references/`）复制到你的 Agent 全局 Skills 目录下的 `mihomo/` 子目录中即可。

**装完后，你可以直接让 Agent 做这些事：**
- 「帮我看看 ChatGPT 现在走的哪个出口，有没有触发 UDP 守卫？」
- 「Claude 的长连接卡住了，帮我定位并精准断开旧连接，不要重启整个代理。」
- 「机场节点能测速，但浏览器打不开网页，帮我查规则、DNS 和实际连接链。」
- 「帮我给本地 CLI / 自动化工具单独配一个固定出口端口。」

**内置操作约束：** 所有权优先 + Controller API 优先（不绕过 GUI 强改运行态 YAML，不并行拉起第二个内核）、错位熔断（核查进程所有权、配置覆盖源与 Windows MSIX AppData 重定向）、按量订阅探活隔离指导与 Zashboard 404 自愈。

### 入口 B：原生常驻部署（Linux / macOS / Windows / OpenWrt）

无需常驻桌面 GUI，代理由系统原生服务独立运行；配置可追踪、运行状态可检查，Agent 与用户共享同一套代理环境。无需手动克隆，在具备本机终端访问能力的 Claude Code / Codex / Gemini CLI / OpenCode 会话中直接发送：

```text
帮我用 https://github.com/Starfie1d1272/mihomo-native 里的 AGENTS.md 为当前设备部署或迁移到 Mihomo Native，优先复用我现有的订阅和配置。
```

1. **自动盘点**：识别 OS/架构、现有客户端（含全部已保存订阅与自定义覆写）、本地节点缓存（脱敏处理，不盲目全量测速）与网络例外。
2. **推荐优先**：按真实节点库存预选合理方案（内核选型、订阅角色、AI 分流或固定出口），在一次精简确认后自动完成剩余部署，不搞冗长问卷。
3. **验证切换与离线恢复**：`mihomo -t` 校验后原子替换，配置系统服务（`systemd` / `launchd` / WinSW / OpenWrt `procd` / OpenClash）+ Zashboard，交付面向日常使用的操作指引与本地离线恢复入口。

## 部署后的日常使用

- **开机自动运行，无需日常维护**：代理随系统服务自启，订阅和 `.mrs` 规则按周期自动更新；不需要打开桌面客户端，也不需要 AI 一直在线。
- **[Zashboard 面板](https://github.com/Starfie1d1272/zashboard)**：默认托管基于已归档原项目独立维护的 Zashboard（桌面访问 `http://127.0.0.1:9090/ui/`，建议安装为浏览器 PWA）；关闭浏览器窗口后，后台原生代理服务依然常驻运行。
- **AI Agent 按需介入**：遇到慢节点、AI 出口异常或新需求时，再用自然语言让装好 Skill 的 Agent 诊断或切换。
- **本地离线恢复入口**：即使代理故障或断网连不上 AI，也可以用部署时由 Agent 生成的本地控制命令一键启停、查看状态或回滚。

- **[运行历史](deploy/running-history.md)**（可选）：独立记录器保留代理组、既有健康检查和故障空窗，关掉浏览器也能继续记录。授权后的 Agent 可直接查询；不要求安装面板，也不会更改内核或分流。

## 界面预览（Zashboard）

| 策略组与 AI 固定出口 | 概览与延迟监控 |
| --- | --- |
| ![Zashboard 策略组与 AI 固定出口](./docs/images/zashboard-groups.png) | ![Zashboard 概览与延迟监控](./docs/images/zashboard-overview.png) |

**实时分流桑基图（国内直连 / AI 分流 / Smart 动态选路）：**

![Zashboard 实时分流桑基图](./docs/images/zashboard-sankey.png)

## 架构一览

```mermaid
flowchart LR
    A["公共模板 (base / client / gateway / gateway-native.yaml)"] --> R["render.py (确定性离线合成)"]
    B["私有配置 (devices.local.yaml · 仓库外)"] --> R
    R --> C["标准 Mihomo YAML (无需额外运行时)"]
    C --> D["Linux (systemd) / macOS (launchd) / Windows (WinSW)"]
    C --> E["OpenWrt 路由器 (原生 procd / OpenClash)"]
    D --> F["Zashboard Web UI + Controller API"]
    E --> F
    G["AI Agent + skills/mihomo/SKILL.md"] --> F
```

## 为什么选择 Mihomo Native？

- **按需极简，能力不减**：
  - **单机场极简**：默认仅生成 1 个可见组 `国外流量` + `全网优选`（同时支持自动优选与直接手选节点），并保留核心 AI 分类与条件 UDP 守卫。
  - **纯手动 / 自建节点**：`roles.automatic: []` 时零隐藏自动组、零后台探活，`国外流量` 直接选用你的节点。
  - **进阶按需开启**：随时在私有配置中启用按需 `regions` 地区优选、独立 `services`（合并 `ai` 或拆分 `claude` / `openai` / `google` / `ai-general` / `youtube` / `tiktok`）、条件 UDP 守卫、`fixed-egress` 指定软件独立固定出口、`extra-proxy-groups`、原生 `dialer-proxy` 链式落地与 `core: smart`。
- **严格的自动探活隔离**：按量计费或手动独享的 `manual` / `reserve` 订阅强制禁用健康检查，`render.py` 与单元测试静态拦截角色越界、端口冲突与直接探活泄露。
- **双内核按需选用**：同时支持官方稳定版 [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases)（`core: standard`，适合小规模/纯手选节点池或包管理器维护）与 [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha)（`core: smart`，适合多节点/多机场自适应选路），各设备按需单行切换（设备和顶层均未设置 `core` 时，渲染器才采用客户端 `standard` / 网关 `smart` 的兼容默认值，详见 [`deploy/core-selection.md`](./deploy/core-selection.md)）。
- **换机无痛复用**：公共规则策略与个人订阅/私钥彻底物理隔离，支持将个人 `devices.local.yaml` 独立放入私有 Git 仓库同步多端（详见 [`deploy/multi-device.md`](./deploy/multi-device.md)）。

## 手动部署与进阶文档

1. 克隆仓库并安装依赖（Python `>= 3.10`）：

   ```bash
   # Linux / macOS
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

   ```powershell
   # Windows PowerShell
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   py -3 -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```

2. 在仓库**外部**创建私有配置（参考 [`devices.example.yaml`](./devices.example.yaml)），填写真实订阅并删掉不需要的示例 Provider（切勿提交到公开仓库）：

   ```bash
   # Linux / macOS
   mkdir -p ../mihomo-private
   cp devices.example.yaml ../mihomo-private/devices.local.yaml
   ```

   ```powershell
   # Windows PowerShell
   New-Item -ItemType Directory -Force ..\mihomo-private | Out-Null
   Copy-Item devices.example.yaml ..\mihomo-private\devices.local.yaml
   ```

3. 渲染目标设备配置：

   ```bash
   # Linux / macOS
   .venv/bin/python render.py --devices ../mihomo-private/devices.local.yaml --target macos

   # Windows PowerShell
   .\.venv\Scripts\python render.py --devices ..\mihomo-private\devices.local.yaml --target windows
   ```

4. 按目标平台指南完成校验、安装与验收：
   - [Linux (systemd)](./deploy/linux/README.md)
   - [macOS (launchd)](./deploy/macos/README.md)
   - [Windows (WinSW)](./deploy/windows/README.md)
   - [OpenWrt (原生 Mihomo / procd)](./deploy/openwrt/README.md)
   - [OpenWrt (OpenClash)](./deploy/openclash/README.md)
   - [内核选型指南 (Standard vs. Smart)](./deploy/core-selection.md)
   - [多设备私有配置同步](./deploy/multi-device.md)
   - [策略架构与边界说明 (`POLICY.md`)](./POLICY.md)

> 开发与契约测试：修改公共模板或渲染器后运行 `.venv/bin/python -m unittest discover -s tests -v`。

## 适用前提与边界（Non-Goals）

- **默认分流基线**：面向中国大陆网络环境（国内域名/IP 及 Steam、游戏平台、NVIDIA、Microsoft、Apple 国区下载直连，其余流量按需代理），使用官方 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) `.mrs` 规则集。
- **非官方声明**：本项目是基于 Mihomo 的独立开源配置框架与 Skill，非 MetaCubeX 官方客户端或内核分支。
- **Non-Goals**：本项目不是新的 GUI 代理客户端、不是订阅转换后端、不引入自研模板 DSL、不运行额外守护进程，也不托管任何节点或订阅链接。

## 相关项目

- [Cexing（策星）](https://github.com/Starfie1d1272/Cexing)：HarmonyOS 原生代理客户端。

## 许可证

[MIT](./LICENSE)
