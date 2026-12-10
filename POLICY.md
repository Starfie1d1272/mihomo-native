# Canonical Proxy Policy v5.0 — Native Mihomo & Configuration Convergence

一套业务策略事实源（`base.yaml`），两个实现形态（桌面原生 Mihomo + Zashboard；路由器 OpenClash 网关），五个典型目标设备（Linux / macOS / Windows / 家庭网关 / 宿舍网关）。

## 1. 核心架构原则

1. **三层正交解耦**：
   - **供给层（Providers）**：表达客观节点来源（`provider-a` / `provider-b` / `provider-c`），不把供应商名称与质量或业务角色硬编码绑定；基础信息/失效提示过滤下沉至 Provider 级 `exclude-filter`。
   - **地区能力层与业务探活层（全部 `hidden: true`）**：仅消费 `automatic` 角色池，面板不可见，避免视觉噪音。
   - **业务入口层（可见策略组）**：Gateway 固定收敛为 **5 个可见入口**；Client 收敛为 **8 个可见入口**（5 业务 + 3 本地固定出口监听器）。
2. **数据源、格式与策略解耦**：
   - 规则数据源：以官方 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 为唯一主数据源。
   - 规则格式：统一采用 Mihomo 原生 `.mrs` 二进制规则集，并声明 `path-in-bundle` 支持 `BundleMRS.7z` 离线冷启动。
   - 规则精简：已被上游完整覆盖的 AI 域名不再手工重复维护；下载优化优先使用国区集合（`steam@cn`、`category-game-platforms-download@cn`、`nvidia@cn`、`microsoft@cn`、`apple-cn`）。
3. **防探活泄露边界**：
   - 仅承担 `manual` / `reserve` 角色（不同时属于 `automatic`）的按量或固定出口订阅，强制 `health-check.enable: false`；是否允许后台探活取决于该 Provider 是否承担 `automatic` 角色，而非是否同时被手动组引用。
   - 引用 `manual` / `reserve` 的 `select` 策略组严禁声明 `url` 或 `interval`，防止内核反向注册周期健康检查。
4. **AI 服务出口隔离与条件 UDP 守卫**：
   - 每条指向 `ChatGPT/Codex`、`Claude`、`Google`、`AI普通服务` 的规则后，紧跟同范围 `AND,((RULE-SET,<name>),(NETWORK,UDP)),REJECT`。
   - 利用 Mihomo 规则引擎在目标适配器不支持 UDP（`SupportUDP() == false`）时跳过并继续向下匹配的特性：节点支持 UDP 时正常转发，不支持时原地拦截，防止 UDP/QUIC 泄露到 `MATCH,国外流量` 或 `DIRECT`。
   - **明确回退边界**：`Claude` 仅允许 `manual` 角色池并配置 `empty-fallback: REJECT`；`Google` 与 `ChatGPT/Codex` 允许手动节点与自动探活共存，若手动选中的节点从订阅消失，内核会回退至列表首项。

## 2. 桌面三端统一基线（Native Mihomo + Zashboard）

- **内核与管理面**：默认使用官方稳定版 [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases)（`core: standard`，推荐 v1.19.33+），并正式支持可选 [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) Smart 内核（`core: smart`）；管理面统一由 Zashboard（`external-ui-url` 原生托管）承担。
- **内核模式与业务分流正交**：切换 `core: smart` 仅替换 5 个隐藏地区优选组的选路机制（`type: smart`、`prefer-asn: true`、`uselightgbm: false`、`collectdata: false`），不改变 8/5 个可见业务组、Claude 手动隔离、ChatGPT/Google 业务探活 Fallback、`manual/reserve` 零探活边界、`.mrs` 规则集与 DNS/TUN 架构。详见 [`deploy/core-selection.md`](./deploy/core-selection.md)。
- **协议栈与 DNS**：统一 `tun.stack: mips`、`dns.enhanced-mode: fake-ip`、`tcp-concurrent: true`、`unified-delay: true`、`find-process-mode: off`。
- **系统 DNS 接管（仅保留真实平台差异）**：
  - Linux：`systemd` + `tun.auto-redirect: true` + `tun.dns-mode: hijack` + `tun.strict-route: true`。
  - Windows：WinSW 系统服务 + `tun.dns-mode: hijack` + `tun.strict-route: true`。
  - macOS：root `launchd` LaunchDaemon + `tun.dns-mode: native`（迁移验收睡眠唤醒、Wi-Fi 切换与认证页后退役 GUI）。
- **Fake-IP 过滤原则**：保持 `fake-ip-filter` 精简（仅放局域网、认证页、NTP/STUN 与私有 VPN 域名）。命中 `DIRECT` 的普通国内与下载域名由 `direct-nameserver` 在直连阶段重新解析，不默认全部塞入 `fake-ip-filter`。
- **Split DNS 保护**：保持 `direct-nameserver-follow-policy: true`，确保 `rule-set:private` 继续走本地网络解析器，不被公共 DoH 覆盖。

## 3. 网关端边界（OpenClash）

- 两台路由器保留 OpenClash 承担 Dnsmasq、OpenWrt 防火墙与 LAN MAC/IP 绕过职责，共享 `base.yaml` 业务策略。
- 地区能力层沿用网关 Smart 内核（`type: smart`、`prefer-asn: true`、`uselightgbm: false`、`collectdata: false`），并保留必要的 ASN/MMDB 依赖检查。
- 家庭网关按需保留 IPv6 与 NAS/DDNS/BT 例外；宿舍网关保持纯 IPv4 与 `geodata-loader: memconservative`。

## 4. 安全与公开边界

- 公开仓库仅包含泛化架构、规则集引用、合成脚本、部署模板与行为契约测试。
- 真实订阅 URL/Token、controller secret、个人域名、节点库存、实测出口 IP、家庭/宿舍内网拓扑及渲染后的生产 YAML 严禁提交至公开仓库，统一通过物理隔离的私有 `devices.local.yaml` 在本地注入渲染。
