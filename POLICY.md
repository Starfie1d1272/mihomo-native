# Canonical Proxy Policy — Native Mihomo & On-Demand Convergence

一套业务策略事实源（`base.yaml` + `render.py`），三种部署形态（桌面原生 Mihomo + Zashboard；OpenWrt 原生 Mihomo 网关；路由器 OpenClash 网关），按用户实际节点库存与业务需求确定性渲染出标准 Mihomo 配置。

## 1. 核心架构原则

1. **三层正交解耦与按需渲染**：
   - **供给层（Providers）**：表达客观节点来源（机场订阅、本地静态节点文件或内联节点），通过 `roles`（`automatic` / `manual` / `reserve`）解耦节点来源与业务角色；基础信息/失效提示过滤下沉至 Provider 级 `exclude-filter`。
   - **自动能力层（全部 `hidden: true`，仅在 `roles.automatic` 非空时生成）**：仅消费 `automatic` 角色池，面板不可见，避免视觉噪音。纯手动或单自建节点（`roles.automatic: []`）不生成任何隐藏自动组，`国外流量` 直接消费 `manual`（并设 `empty-fallback: REJECT`）。
   - **业务入口层（可见策略组，按需生成）**：始终包含 `国外流量`；按 `services`（如 `ai`、`claude`、`openai`、`google`、`ai-general`、`youtube`、`tiktok`）和 `fixed-egress`（可选独立出口组与本机回环监听端口）按需展开可见组，零个人偏好硬编码。
2. **数据源、格式与规则/DNS 统一顺序**：
   - 规则数据源：以官方 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 为唯一主数据源。
   - 规则格式：统一采用 Mihomo 原生 `.mrs` 二进制规则集，并声明 `path-in-bundle` 支持 `BundleMRS.7z` 离线冷启动；完整保留公共 `rule-providers` 定义，确保用户通过 `extra-rules` 原生扩展引用时不会被误删。
   - **业务分类与独立分组解耦**：即使在极简模式下（`services: {}`），仍保留基础 AI 分类与条件 UDP 守卫（默认指向 `国外流量`），并由单一有序绑定驱动 `rules` 与 `dns.nameserver-policy` 的顺序一致：`rule-set:private` → `rule-set:google-cn` → 业务规则/DNS 策略 → 国内大集合（`cn-domain` 等）。若启用独立 `google` 分组但未单独配置 `youtube`，渲染器自动在 `google` 之前插入 `youtube -> 国外流量`（含对应 DNS 策略），防止 `google.mrs` 吞掉 YouTube 流量。
   - 下载优化优先使用国区直连集合（`steam@cn`、`category-game-platforms-download@cn`、`nvidia@cn`、`microsoft@cn`、`apple-cn`）；广告拦截（`enable-ads-rule`）默认关闭，按需开启。
3. **防探活泄露与真实探活调度语义**：
   - 仅承担 `manual` / `reserve` 角色（不同时属于 `automatic`）的按量或固定出口订阅，强制 `health-check.enable: false`。
   - 引用 `manual` / `reserve` 的 `select` 策略组严禁声明 `url` 或 `interval`；`extra-proxy-groups` 中的自动探活组同样受边界校验约束，禁止直接引用 `manual`/`reserve` 独享 Provider 或使用 `include-all` / `include-all-providers` 绕过。
   - **Mihomo 探活周期语义（源码已核对）**：在 Mihomo 的 `RegisterHealthCheckTask` 中，Provider 自身若已配置周期 `health-check.interval`，`fallback` / `url-test` 组上的 `interval` 不会覆盖 Provider 已有周期（仅在 Provider 未设周期时生效）。渲染器在 AI `fallback` 组上统一保留默认 `interval: 300`，直接复用内核原生语义而不在渲染器中增加额外分支。
4. **出口约束分级路由**：

   | 约束类型 | 典型场景 | 推荐路由机制 |
   | --- | --- | --- |
   | 无强出口约束 | 常规海外浏览、GitHub、常规下载 | `国外流量`（`全网优选` + 按需地区优选） |
   | 地区偏好 | 流媒体解锁、低延迟区域 | 按需 `regions` 地区优选组（或业务目标绑定） |
   | 风控敏感 / 需抗漂移 | ChatGPT、Gemini、Claude | 按需独立 AI 组 + 条件 UDP 守卫；高敏服务仅走 `manual` 并设 `empty-fallback: REJECT` |
   | 强固定出口 | CLI / 爬虫 / 特定会话绑定 | 可选 `fixed-egress`（独立 `select` 组 + 本机 `127.0.0.1` 监听器） |
   | 链式落地（家宽/静态 IP） | 中转 + 落地双跳 | 在静态节点中使用 Mihomo 原生 `dialer-proxy`（不自造 DSL） |

5. **AI 服务出口隔离与条件 UDP 守卫**：
   - 启用 AI 相关服务（`ai` / `openai` / `google` / `claude` / `ai-general`）时，每条规则后默认紧跟同范围 `AND,((RULE-SET,<name>),(NETWORK,UDP)),REJECT`。
   - 利用 Mihomo 规则引擎在目标适配器不支持 UDP（`SupportUDP() == false`）时跳过并继续向下匹配的特性：节点支持 UDP 时正常转发，不支持时原地拦截，防止 UDP/QUIC 泄露到 `MATCH,国外流量` 或 `DIRECT`。
6. **Agent 运维与配置协作原则**：
   - **API-first & Ownership-first**：排查与切换节点优先走 Controller API，遵守当前运行客户端的配置所有权与生命周期，不绕过托管 GUI 强改生成文件，不并行拉起第二份内核实例。
   - **Recommendation-first**：默认根据盘点到的真实节点库存与环境给出直接推荐与默认合理配置，仅在涉及关键偏好取舍、缺失输入或破坏性变更时向用户确认，避免把 Agent 变成逐项追问的问卷机器人。

## 2. 桌面三端统一基线（Native Mihomo + Zashboard）

- **内核与管理面**：同时支持官方稳定版 [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases)（`core: standard`，推荐 v1.19.33+）与 [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) Smart 内核（`core: smart`），按节点库存与维护偏好单行选用（设备和顶层均未设置 `core` 时，渲染器才采用客户端 `standard` / 网关 `smart` 的兼容默认值）；管理面统一由 [Zashboard](https://github.com/Starfie1d1272/zashboard)（`external-ui-url` 原生托管）承担。
- **内核模式与业务分流正交**：切换 `core: smart` 仅替换启用的隐藏地区优选组的选路机制（`type: smart`、`prefer-asn: true`、`uselightgbm: false`、`collectdata: false`），不改变可见业务组、`manual/reserve` 零探活边界、`.mrs` 规则集与 DNS/TUN 架构。详见 [`deploy/core-selection.md`](./deploy/core-selection.md)。
- **协议栈与 DNS**：统一 `tun.stack: mips`、`dns.enhanced-mode: fake-ip`、`tcp-concurrent: true`、`unified-delay: true`、`find-process-mode: off`。
- **系统 DNS 接管（仅保留真实平台差异）**：
  - Linux：`systemd` + `tun.auto-redirect: true` + `tun.dns-mode: hijack` + `tun.strict-route: true`。
  - Windows：WinSW 系统服务 + `tun.dns-mode: hijack` + `tun.strict-route: true`。
  - macOS：root `launchd` LaunchDaemon + `tun.dns-mode: native`（迁移验收睡眠唤醒、Wi-Fi 切换与认证页后退役 GUI）。
- **Fake-IP 过滤与 Split DNS 保护**：保持 `fake-ip-filter` 精简（仅放局域网、认证页、NTP/STUN 与私有 VPN 域名）；保持 `direct-nameserver-follow-policy: true`，并确保设备级 `dns.nameserver-policy`（如 macOS 的 `rule-set:private -> dhcp://en0`）在合并动态服务 DNS 策略时不被覆盖。

## 3. 网关端边界（OpenWrt 原生 Mihomo / OpenClash）

- **OpenWrt 原生网关（`kind: gateway-native`）**：由 `procd` 直接托管 Mihomo，通过薄 `fw4` nftables 片段（`/etc/nftables.d/50-mihomo-dns.nft`）将 LAN DNS 劫持到 Mihomo `:7874`，仅将本地域名（如 `+.lan`）转发给本机 `dnsmasq`；默认 `external-controller: 127.0.0.1:9090`，仅在配置强 `secret` 时显式放开到局域网。详见 [`deploy/openwrt/README.md`](./deploy/openwrt/README.md)。
- **OpenClash 网关（`kind: gateway`）**：保留 OpenClash 承担 Dnsmasq、OpenWrt 防火墙与 LAN MAC/IP 绕过职责，共享 `base.yaml` 业务策略。
- 地区能力层按设备 `core` 设置运行（启用 `core: smart` 时保持 `type: smart`、`prefer-asn: true`、`uselightgbm: false`、`collectdata: false`，并保留必要的 ASN/MMDB 依赖检查）；低内存路由器保持 `geodata-loader: memconservative` 与 `uselightgbm: false`。

## 4. 安全与公开边界

- 公开仓库仅包含泛化架构、规则集引用、确定性渲染脚本、部署模板与行为契约测试。
- 真实订阅 URL/Token、controller secret、个人域名、节点库存、实测出口 IP、家庭/宿舍内网拓扑及渲染后的生产 YAML 严禁提交至公开仓库，统一通过物理隔离的私有 `devices.local.yaml` 在本地注入渲染。
