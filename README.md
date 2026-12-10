# Mihomo Native

[![CI](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml/badge.svg)](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Mihomo](https://img.shields.io/badge/Mihomo-%3E%3D%201.19.33-brightgreen)](https://github.com/MetaCubeX/mihomo/releases)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-8A2BE2)](./skills/mihomo/SKILL.md)

**简体中文** | [English](./README.en.md)

**Agent-native · Skill-powered · Always-on** —— 一套面向 AI Agent 时代设计的 **Mihomo 运维技能（Skill）与跨平台原生常驻配置框架**。

告别臃肿的桌面代理 GUI、不可控的配置覆盖与黑盒报错：你可以只安装 **Mihomo Skill** 让 AI 安全运维你现有的 Clash Verge Rev / Clash Party / FlClash / OpenClash，也可以通过 [`AGENTS.md`](./AGENTS.md) 让 Coding Agent 一键部署轻量、白盒、开机自启的**原生 Mihomo 系统服务 + Zashboard**。

## 两个入口，按需选择

### 入口 A：仅安装 Mihomo Skill（无需更换现有客户端）

如果你正在使用 **Clash Verge Rev、Clash Party (Mihomo Party)、FlClash 或 OpenClash**，可以直接安装本仓库内置的 [`skills/mihomo/SKILL.md`](./skills/mihomo/SKILL.md)，让 Claude Code / Codex / Gemini CLI 等 Agent 具备精准的 Mihomo 排障与控制能力：

```bash
npx skills add Starfie1d1272/mihomo-native --skill mihomo -g
```

> 不使用 Node.js 时，直接将 [`skills/mihomo/SKILL.md`](./skills/mihomo/SKILL.md) 复制到你的 Agent 全局 Skills 目录即可。

**装完后，你可以直接让 Agent 做这些事：**
- 「帮我看看 ChatGPT 现在走的哪个出口，有没有触发 UDP 守卫？」
- 「Claude 的长连接卡住了，帮我定位并精准断开旧连接，不要重启整个代理。」
- 「机场节点能测速，但浏览器打不开网页，帮我查规则、DNS 和实际连接链。」
- 「帮我给本地 CLI / 自动化工具单独配一个固定出口端口。」

**背后内置的安全边界：** 所有权优先 + Controller API 优先（绝不绕过 GUI 强改运行态 YAML 或并行拉起第二个内核）、错位熔断（核查进程所有权、配置覆盖源与 Windows MSIX AppData 重定向）、按量订阅零探活保护与 Zashboard 404 自愈。

### 入口 B：原生常驻部署（Always-on 白盒服务）

无需手动克隆，直接在任意 Claude Code / Codex / Gemini CLI / OpenCode 会话中指向本仓库的 [`AGENTS.md`](./AGENTS.md) 即可自动完成部署或迁移：

```text
帮我用 https://github.com/Starfie1d1272/mihomo-native 里的 AGENTS.md 为当前设备部署或迁移到 Mihomo Native，优先复用我现有的订阅和配置。
```

1. **自动盘点**：识别 OS/架构、现有客户端、本地节点缓存（不泄露密钥、不盲目全量测速）与网络例外。
2. **推荐优先**：按你的真实节点库存给出默认合理组合（单机场自动+手选、纯手动/自建节点、多机场 AI 分流、本地固定出口或 Smart 内核），不搞冗长问卷。
3. **安全切换与离线恢复**：`mihomo -t` 校验后再原子替换，配置系统服务（`systemd` / `launchd` / WinSW / OpenClash）+ Zashboard，并默认交付本地离线恢复命令与完整回滚路径。

## 部署后的日常使用

- **Zashboard 面板**：桌面默认访问 `http://127.0.0.1:9090/ui/`（建议安装为浏览器 PWA）；关闭浏览器窗口后，后台原生代理服务依然常驻运行。
- **AI Agent 随时接管**：遇到慢节点、AI 出口异常或新需求时，直接用自然语言让装好 Skill 的 Agent 诊断或切换。
- **本地离线恢复入口**：即使断网或没有在线 Agent，也可以用部署时附带的本地控制命令一键启停、查看状态或回滚。

## 架构一览

```mermaid
flowchart LR
    A["公共模板 (base / client / gateway.yaml)"] --> R["render.py (确定性离线合成)"]
    B["私有配置 (devices.local.yaml · 仓库外)"] --> R
    R --> C["标准 Mihomo YAML (零私有 DSL)"]
    C --> D["Linux (systemd) / macOS (launchd) / Windows (WinSW)"]
    C --> E["OpenWrt 路由器 (OpenClash)"]
    D --> F["Zashboard Web UI + Controller API"]
    E --> F
    G["AI Agent + skills/mihomo/SKILL.md"] --> F
```

## 为什么选择 Mihomo Native？

- **按需极简，能力不减**：
  - **单机场极简**：默认仅生成 1 个可见组 `国外流量` + `全网优选`，同时保留核心 AI 分类与条件 UDP 守卫。
  - **纯手动 / 自建节点**：`roles.automatic: []` 时零隐藏自动组、零后台探活，`国外流量` 直接选用你的节点。
  - **进阶按需开启**：随时在私有配置中启用按需 `regions` 地区优选、独立 `services`（合并 `ai` 或拆分 `claude` / `openai` / `google` / `ai-general` / `youtube` / `tiktok`）、条件 UDP 守卫、`fixed-egress` 本地回环固定出口、`extra-proxy-groups`、原生 `dialer-proxy` 链式落地与 `core: smart`。
- **严格的零探活泄露边界**：按量计费或手动独享的 `manual` / `reserve` 订阅强制禁用健康检查，`render.py` 与单元测试静态拦截角色越界、端口冲突与直接探活泄露。
- **双内核正交支持**：桌面默认官方稳定版 [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases)（`core: standard`），网关默认 [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha)（`core: smart`），各设备均可单行切换（详见 [`deploy/core-selection.md`](./deploy/core-selection.md)）。
- **无痛跨设备复用**：公共规则策略与个人订阅/私钥彻底物理隔离，支持将个人 `devices.local.yaml` 独立放入私有 Git 仓库同步多端（详见 [`deploy/multi-device.md`](./deploy/multi-device.md)）。

## 手动部署与进阶文档

1. 克隆仓库并创建 Python 虚拟环境（Python `>= 3.10`）：

   ```bash
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

2. 在仓库**外部**创建私有配置（参考 [`devices.example.yaml`](./devices.example.yaml)），切勿把真实订阅 URL 或 secret 提交到公开仓库：

   ```bash
   mkdir -p ../mihomo-private
   cp devices.example.yaml ../mihomo-private/devices.local.yaml
   ```

3. 渲染目标设备配置并运行校验：

   ```bash
   .venv/bin/python render.py --devices ../mihomo-private/devices.local.yaml --target macos
   .venv/bin/python -m unittest discover -s tests -v
   ```

4. 按目标平台指南完成校验、安装与验收：
   - [Linux (systemd)](./deploy/linux/README.md)
   - [macOS (launchd)](./deploy/macos/README.md)
   - [Windows (WinSW)](./deploy/windows/README.md)
   - [OpenWrt (OpenClash)](./deploy/openclash/README.md)
   - [内核选型指南 (Standard vs. Smart)](./deploy/core-selection.md)
   - [多设备私有配置同步](./deploy/multi-device.md)
   - [策略架构与边界说明 (`POLICY.md`)](./POLICY.md)

## 适用前提与边界（Non-Goals）

- **默认分流基线**：面向中国大陆网络环境（国内域名/IP 及 Steam、游戏平台、NVIDIA、Microsoft、Apple 国区下载直连，其余流量按需代理），使用官方 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) `.mrs` 规则集。
- **Non-Goals**：本项目不是新的 GUI 代理客户端、不是订阅转换后端、不引入自研模板 DSL、不运行额外守护进程，也不托管任何节点或订阅链接。

## 许可证

[MIT](./LICENSE)
