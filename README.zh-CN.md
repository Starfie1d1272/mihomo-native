# Mihomo Native

**全天候智能分流，原生后台运行，Agent 辅助管理。**

[English](./README.md) · [设计文档 (`POLICY.md`)](./POLICY.md) · [内核选择指南](./deploy/core-selection.md) · [Agent 部署指引 (`AGENTS.md`)](./AGENTS.md) · [运维 Skill (`skills/mihomo/SKILL.md`)](./skills/mihomo/SKILL.md)

一套开箱即用、为全天候常驻设计的跨平台 [Mihomo](https://github.com/MetaCubeX/mihomo) 代理方案，支持 Linux、macOS、Windows 原生系统服务与 OpenWrt 网关（独立部署与配置项目，非 MetaCubeX 官方客户端或内核分支）。

国内网站与国内下载优先直连，海外访问与 AI 服务自动分流；订阅与规则集后台自动更新，[Zashboard](https://github.com/Zephyruso/zashboard) 按需打开，让代理成为稳定安静的系统网络基础设施，而不是需要反复开关的常驻应用。

## 特性

- **全天候智能分流** — 为 24 小时常驻使用设计：国内网站与 Steam、NVIDIA、Microsoft、Apple 等国内下载 CDN 优先直连，海外与 AI 服务自动分流，订阅与 `.mrs` 规则集后台自动更新。
- **Agent 辅助，开箱即用** — 本地 Coding Agent 自动预检环境、迁移已有订阅、推荐合适内核并完成原生服务部署与日常诊断，无需从零手写复杂代理规则。
- **原生服务，按需管理** — 桌面端由系统服务托管 Mihomo（`systemd` / `launchd` / WinSW），本地托管 Zashboard（`http://127.0.0.1:9090/ui/`），关闭面板不影响代理运行。
- **自由选择代理内核** — 桌面端同时支持官方 **标准 Mihomo**（`url-test`）与 **Mihomo Smart**（基于真实连接质量的自适应选路），共享相同的规则、DNS、固定出口与面板体验。
- **Configuration as Code** — 公共分流策略（`base.yaml`）与个人订阅和设备差异彻底分离，在多台桌面与 OpenClash 网关间统一维护、清晰审查与随时回滚。
- **面向 AI 与多订阅场景** — ChatGPT/Codex、Claude、Google 与其他 AI 服务独立选路（含条件 UDP 守卫），桌面端 8 个可见策略组（网关 5 个），支持单订阅、本地节点文件（`file`/`inline`）或自动池 + 手动按量池组合。

## 自由选择代理内核

桌面端支持通过设备级 `core` 字段在官方 Mihomo 与 Mihomo Smart 之间自由选择（默认桌面 `standard`、网关 `smart`）：

- **标准 Mihomo**（[MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases)）：官方稳定版配合基于延迟的 `url-test` 自动优选，维护省心、行为可预测，适合通过系统包管理器自动更新。
- **Mihomo Smart**（[vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha)）：滚动 Alpha 分支，结合历史连接质量、目标网络（ASN）与可选 `policy-priority` 节点权重进行智能选路，适合多节点环境下进一步优化真实吞吐与可用性。

两种内核共享同一套分流规则、DNS 策略、固定出口和 Zashboard 管理方式，自动选路及部分协议能力判断（如 UDP）由所选内核决定。首次部署时，Agent 会根据当前网络环境介绍两种方案并由你选择。详见 [`deploy/core-selection.md`](./deploy/core-selection.md)。

## 快速开始

### 方式一：使用 AI Agent 部署（推荐）

把下面这段话发给 Codex、Claude Code、Gemini CLI、Cursor 或其他具有本地终端能力的 Agent：

```text
请根据以下指引，帮我在当前设备上部署或迁移至 mihomo-native，优先复用已有的代理配置和订阅，并验证实际运行情况，同时保留回滚路径。

https://raw.githubusercontent.com/Starfie1d1272/mihomo-native/main/AGENTS.md
```

支持四种起点：
- **已有私有配置仓库（新设备）**：如果已在其他设备上用私有 Git 仓库维护 `devices.local.yaml`，提示仓库地址即可让 Agent 直接克隆并复用现有订阅与角色分配。
- **已有代理客户端**（Clash Verge Rev、Mihomo Party、服务商客户端、OpenClash）：Agent 会检查现有配置与订阅元数据，迁移可用的订阅、自定义请求头及内网例外。
- **已有本地配置或节点文件**：即使手头只有静态节点 YAML 而没有订阅链接，也可以直接复用 Mihomo 原生的 `file` / `inline` Provider，无需订阅转换器。
- **从零开始**：去你的代理服务商后台复制 Clash / Mihomo 订阅链接，按 Agent 提示填入即可。

### 方式二：手动部署

**前置要求**：官方 [Mihomo](https://github.com/MetaCubeX/mihomo/releases) `>= v1.19.33`、**Python 3.10+**（CI 使用 3.15，本地无需专门升级系统 Python），以及 Clash/Mihomo 订阅链接或本地节点 YAML。

1. **克隆仓库**

   ```bash
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   ```

2. **创建虚拟环境并安装 PyYAML**（避免触发 PEP 668 系统 Python 限制）

   Linux / macOS：
   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   Windows（PowerShell）：
   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. **在仓库外部准备私有配置**

   将 `devices.example.yaml` 复制到仓库外的私有路径（例如 `../private/devices.local.yaml`），填入你的订阅或节点信息。

   **单订阅示例**（记得删掉 `providers:` 下未使用的 `provider-b` 和 `provider-c`）：
   ```yaml
   roles:
     automatic: [provider-a]
     manual: [provider-a]
     reserve: []
   ```

   **本地节点文件示例**（无需订阅链接；`path` 相对于 Mihomo HomeDir，文件内为标准 `proxies:` 节点列表；也可使用 `type: inline` 配合 `payload:`）：
   ```yaml
   providers:
     provider-a:
       type: file
       path: ./providers/existing-nodes.yaml

   roles:
     automatic: [provider-a]
     manual: [provider-a]
     reserve: []
   ```

   *（提示：如果你的订阅不包含日/美/德地区节点，请在私有配置中按真实地区调整 `region-filters`，避免把其他地区节点映射进固定国家出口组名下。）*

4. **只生成当前目标设备的配置**

   Linux / macOS（macOS 请使用 `--target macos`）：
   ```bash
   .venv/bin/python render.py \
     --devices ../private/devices.local.yaml \
     --target linux
   ```

   Windows（PowerShell）：
   ```powershell
   .\.venv\Scripts\python.exe render.py `
     --devices ..\private\devices.local.yaml `
     --target windows
   ```

   支持目标：`linux`、`macos`、`windows`、`gateway-home`、`gateway-dorm`。渲染产物通过 `tempfile.mkstemp` 原子写入（POSIX 默认 `0600` 权限）。

5. **按对应平台文档安装、校验并启动服务**

| 平台 | 运行方式 | 部署指南 |
| --- | --- | --- |
| Linux | 原生 Mihomo + `systemd` | [`deploy/linux/README.md`](./deploy/linux/README.md) |
| macOS | 原生 Mihomo + `launchd`（`dns-mode: native`） | [`deploy/macos/README.md`](./deploy/macos/README.md) |
| Windows | 原生 Mihomo + WinSW（v2.14.2+） | [`deploy/windows/README.md`](./deploy/windows/README.md) |
| OpenWrt 路由器 | OpenClash（Smart 内核） | [`deploy/openclash/README.md`](./deploy/openclash/README.md) |

## 管理代理（Zashboard）

桌面端启动 Mihomo 后，访问本机管理面板：

[`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/)

Zashboard 由 Mihomo 通过 `external-ui-url` 自动下载并托管，无需单独安装。你可以在这里切换节点、选择策略组、查看实时连接和更新订阅。

推荐将 Zashboard 添加为桌面网页应用（PWA）方便日常使用：在 Chrome / Edge 中选择 **“安装应用”**，或在 macOS Safari 中选择 **“文件 → 添加到程序坞”**。关闭面板窗口不影响 Mihomo 系统服务继续运行。*（OpenClash 网关请访问路由器上实际配置的 OpenClash 面板地址。）*

### 日常控制

通过 Zashboard 可以随时切换节点、路由模式或开关 TUN（这类运行时调整不会改写 YAML，重载或重启服务后恢复配置默认值）：

- **规则模式**：日常推荐，按配置执行国内直连、AI 专用出口与自动优选分流。
- **全局 / 直连模式**：临时绕过普通分流规则；绑定独立策略组的固定出口监听器不受影响。
- **关闭 TUN**：停止系统级透明代理，同时保留本机显式代理端口与 Zashboard 面板。
- **完全启停 Mihomo**：使用对应平台的系统服务管理方式（见各平台部署指南）；停止服务会同时停止代理端口与面板。
- **可选本地快捷控制**：部署完成后，可按需让 Agent 在本机创建一个轻量的快捷命令（例如 `proxy on` / `proxy off` / `proxy restart` / `proxy status`，非内置 CLI 或常驻进程），封装系统服务启停，在网络异常或在线 Agent 不可用时也能一键离线恢复。

## 使用 Agent 管理代理

除了 Zashboard，你也可以在任意开发项目中直接让 Codex、Claude Code、Cursor、Gemini CLI、DSH 或 Hermes 检查和维护本机代理。

本项目内置了一个轻量的 Mihomo Skill（`skills/mihomo/SKILL.md`），覆盖服务健康检查、DNS 与路由诊断、AI 出口查询、长连接假死清理以及配置更新。

推荐安装到用户级环境，跨项目随时可用：

```bash
npx skills add Starfie1d1272/mihomo-native --skill mihomo -g
```

安装后直接向 Agent 提问即可，例如：
- 检查 Claude 当前使用的代理节点。
- 为什么 GitHub Release 下载这么慢？
- 看看 Steam 下载是否走了直连。
- 检查当前 DNS 和分流规则是否正常。
- 更新本机的 `mihomo-native`。

首次通过 Agent 部署时，也可以让它顺手安装该 Skill（没有 Node.js 时可直接安装到当前 Agent 的用户级 Skill 目录）。Skill 不需要额外的后台服务，也不是 Mihomo 的运行依赖。如需对外分享导出的部署会话日志，记得先脱敏其中的订阅链接、代理凭据和 Controller secret。

## 多设备配置管理

如果你在多台电脑或 OpenClash 路由器上使用本项目，可以将个人 `devices.local.yaml` 保存在独立的私有 Git 仓库中，与本项目的公共模板配合使用。

这样可以集中维护订阅来源、默认出口和设备差异，并保留完整的版本历史与回滚能力。桌面端可以独立拉取并渲染更新，OpenClash 路由器则可由主力机集中渲染后上传；你也可以让 Agent 协助建立私有配置仓库并更新受影响的设备。

完整目录结构、凭据处理选择与更新流程见 [`deploy/multi-device.md`](./deploy/multi-device.md)。

## 日常更新

日常节点和规则更新由 Mihomo 自动完成，只有在修改公共模板或私有设备参数时才需要重新运行 `render.py`：

| 更新对象 | 更新方式 |
| --- | --- |
| **订阅节点** | Mihomo 通过 HTTP `proxy-providers` 自动刷新（默认每小时）。 |
| **MRS 规则集** | Mihomo 通过 `rule-providers` 自动刷新（默认每 24 小时）。 |
| **公共模板或私有配置** | 按需拉取公共模板或私有配置仓库的更新（`git pull --ff-only`）→ 重新执行 `render.py --devices <private-spec> --target <device>` → 用目标内核跑 `-t` 校验 → 覆盖配置并重载或重启服务（**如有其他受影响设备，请同步重新部署**）。 |
| **Mihomo 内核** | 标准版通过系统包管理器（`pacman` / `brew` 等）或 [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases) 更新；Smart 版通过 [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) 更新（详见 [`deploy/core-selection.md`](./deploy/core-selection.md)）。 |
| **Agent Skill** | `npx skills update mihomo -g`（或手动更新用户级 Skill 目录中的 `SKILL.md`）。 |

## 设计文档、开发测试与许可

- **架构与行为契约**：[`POLICY.md`](./POLICY.md)
- **静态契约测试**：

  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

- **开源许可**：[MIT](./LICENSE)（仅覆盖本仓库模板、脚本与文档，不打包分发第三方规则集与内核二进制）。
