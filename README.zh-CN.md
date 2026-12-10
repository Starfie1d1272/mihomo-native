# mihomo-unified-config

**一套配置，统一桌面与路由器代理——桌面跑原生 Mihomo，网关跑 OpenClash，统一用 Zashboard 管理。**

[English](./README.md) · [架构与策略边界 (`POLICY.md`)](./POLICY.md) · [Agent 部署指引 (`AGENTS.md`)](./AGENTS.md)

## 为什么从 Clash Verge 或机场客户端迁到这里？

市面上代理客户端很多（Clash Verge Rev、Mihomo Party、各家机场套壳客户端），但桌面端本质上都是在同一个 Mihomo 内核外面套一层 GUI 来管订阅、开 TUN、看面板。只要你用超过一台设备，很快就会遇到几个老问题：每台机器各有一套零散的 Merge 覆写脚本、面板里堆了三四十个杂乱策略组、AI 节点动不动漂移或者 UDP 漏流、Steam/NVIDIA 国内高速下载被误送进代理烧流量。

Mihomo 官方内核（`>= v1.19.33`）现在已经原生补齐了 `mips` 协议栈、系统级 `tun.dns-mode` 以及内置托管 [Zashboard](https://github.com/Zephyruso/zashboard)，其实不再需要额外常驻一个重型桌面套壳：

- **去套壳、原生轻量**：桌面三端直接由系统服务托管官方 Mihomo（`systemd` / `launchd` / WinSW），内核通过 `external-ui-url` 原生拉取并托管 [Zashboard](https://github.com/Zephyruso/zashboard)，打开 `http://127.0.0.1:9090/ui/` 即可管理，还能一键安装为桌面网页应用（PWA），获得独立窗口却零常驻套壳开销。
- **一套规则定义，告别配置漂移**：Linux、macOS、Windows 和 OpenClash 路由器共用同一份 `base.yaml` 分流策略，不再每台机器各维护一套互相打架的 Merge 覆写脚本（修改公共模板后，各设备按需重新渲染并部署即可保持一致）。
- **开箱即用的实战分流**：桌面端只保留 **8 个可见策略组**（网关 **5 个**）；Claude / ChatGPT / Google / 普通 AI 独立出口隔离并带条件 UDP 守卫；Steam、NVIDIA、Microsoft、Apple 国区 CDN 自动走直连。
- **单订阅 / 多订阅都好用**：只有一家机场也能直接跑；多订阅时可把自动测速池和按量计费的固定出口彻底隔离，避免后台探活白烧流量。
- **Agent-first 部署**：把一句提示词扔给本地 Coding Agent，自动完成环境探测、旧配置迁移、渲染校验和回滚保护；同时也保留完整、可独立执行的手动部署路径。

## 快速开始

### 方式一：用 AI Agent 自动部署（推荐）

把下面这段话直接发给有本地终端能力的 Claude Code、Codex、Gemini CLI 或 Cursor：

```text
请阅读以下部署指引，检查我当前的系统和已有代理环境，帮我安装或迁移至 mihomo-unified-config，并验证实际运行情况。保留现有可用配置作为回滚方案。

https://raw.githubusercontent.com/Starfie1d1272/mihomo-unified-config/main/AGENTS.md
```

无论你现在处于哪种状态都能直接接上：
- **已经在用 Clash Verge / Mihomo / 机场客户端**：Agent 会直接从你现有的本地配置里提取订阅链接、自定义 UA 和内网例外，并保留原客户端作为回滚方案，验收通过前不会卸载。
- **从零开始、手头只有机场账号**：去你的机场后台找到 **Clash / Mihomo 订阅链接**（通常叫“复制 Clash 订阅”或“一键导入 Clash”），Agent 询问时粘贴给它即可。

### 方式二：手动部署

**前置要求**：官方 [Mihomo](https://github.com/MetaCubeX/mihomo/releases) `>= v1.19.33`、**Python 3.10+**（CI 用 3.15 跑测试，本地无需为了渲染 YAML 专门升级系统 Python），以及至少一个 Clash/Mihomo 订阅链接。

1. **克隆仓库**

   ```bash
   git clone https://github.com/Starfie1d1272/mihomo-unified-config.git
   cd mihomo-unified-config
   ```

2. **创建虚拟环境并安装 PyYAML**（避免 Arch / Debian / macOS 触发 PEP 668 系统 Python 报错）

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

   把 `devices.example.yaml` 复制到仓库外的私有目录（例如 `../private/devices.local.yaml`），填入从机场后台复制的 Clash/Mihomo 订阅链接。

   **只有一家机场订阅？** 不需要填满三个示例源，直接让同一个订阅同时承担 `automatic` 和 `manual` 角色，删掉多余示例即可：

   ```yaml
   roles:
     automatic: [provider-a]
     manual: [provider-a]
     reserve: []
   ```

   *（说明：承担 `automatic` 角色的订阅会参与后台延迟测速；如果你另有按量计费的固定出口订阅，再单独拆到 `manual`/`reserve` 即可确保零后台探活。）*

4. **只生成当前设备的配置**

   ```bash
   .venv/bin/python render.py \
     --devices ../private/devices.local.yaml \
     --target linux
   ```

   支持的目标：`linux`、`macos`、`windows`、`gateway-home`、`gateway-dorm`。POSIX 下会通过 `tempfile.mkstemp` 原子写入并默认保持 `0600` 权限。

5. **按对应平台文档安装、校验并启动服务**

| 平台 | 运行方式 | 部署文档 | 当前状态 |
| --- | --- | --- | --- |
| Linux | 原生 Mihomo + `systemd` | [`deploy/linux/README.md`](./deploy/linux/README.md) | 已通过 CI 官方内核校验，待实机切换 |
| macOS | 原生 Mihomo + `launchd`（`dns-mode: native`） | [`deploy/macos/README.md`](./deploy/macos/README.md) | 已通过 CI 官方内核校验，退役 GUI 前请跑完文档内验收清单 |
| Windows | 原生 Mihomo + WinSW（v2.14.2+） | [`deploy/windows/README.md`](./deploy/windows/README.md) | 已通过 CI 官方内核校验，待实机切换 |
| OpenWrt 路由器 | OpenClash（Smart 内核） | [`deploy/openclash/README.md`](./deploy/openclash/README.md) | 需在路由器上用本地 Smart 内核执行 `clash_meta -t` 验收 |

6. **打开 Zashboard 管理面板（推荐安装为桌面应用）**

   Mihomo 已通过 `external-ui-url` 原生自动拉取并托管 [Zashboard](https://github.com/Zephyruso/zashboard)，无需额外安装任何前端。服务启动后在浏览器访问 [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) 即可查看连接、切换策略组和固定出口节点。

   **小技巧**：Zashboard 原生支持 PWA。在 Chrome/Edge 地址栏点击 **“安装应用”**，或在 macOS Safari 点 **“文件 → 添加到程序坞”**，就能把它固定成独立桌面应用窗口，平时体验和原生客户端一样，关掉窗口后零内存占用。

## 日常更新怎么维护？

平时更新节点或规则**不需要**重新跑 `render.py`，四类更新各管各的：

| 更新对象 | 更新方式 |
| --- | --- |
| **机场订阅节点** | Mihomo 通过 HTTP `proxy-providers` 自动拉取（默认每小时）。 |
| **MRS 规则集** | Mihomo 通过 `rule-providers` 自动更新（默认每 24 小时）。 |
| **本仓库配置模板** | `git pull` → 重新执行 `render.py --target <device>` → `mihomo -t` 校验 → 覆盖配置并重启服务（**如有其他设备，记得同步重新部署**以保持一致）。 |
| **Mihomo 内核** | 通过系统包管理器（`pacman` / `brew` 等）或 [GitHub Releases](https://github.com/MetaCubeX/mihomo/releases) 升级。 |

## 设计文档、开发测试与许可

- **完整架构与行为边界**：见 [`POLICY.md`](./POLICY.md)（策略组三层解耦、DNS 分流、条件 UDP 守卫与私有安全边界）。
- **运行静态契约测试**：

  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

- **开源许可**：[MIT](./LICENSE)（仅覆盖本仓库脚本、模板与文档，不打包分发第三方规则集与内核二进制）。
