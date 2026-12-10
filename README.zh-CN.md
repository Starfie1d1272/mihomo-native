# mihomo-unified-config

[English](./README.md)

一套极简、跨平台统一的 [Mihomo](https://github.com/MetaCubeX/mihomo) 原生参考配置，覆盖 Linux / macOS / Windows 原生桌面客户端与 OpenClash 网关，采用单一事实源、多订阅角色解耦、MetaCubeX 官方 `.mrs` 规则集与 AI 独立出口隔离。

## 核心特点

- **单一业务事实源**：所有 `.mrs` 规则集、分流规则与地区正则维护在 `base.yaml`，共用策略组结构由 `render.py` 确定性生成；平台与拓扑差异收敛在 `client.yaml`、`gateway.yaml` 与极简 `devices.yaml` 中。
- **极简面板收敛 + 空组防直连**：网关端固定 **5 个可见策略组**，桌面端固定 **8 个可见策略组**（5 业务入口 + 3 本地固定出口监听端口）；全部 7 个隐藏自动优选组显式配置 `empty-fallback: REJECT`，避免空节点池退化为 `COMPATIBLE`（等效 `DIRECT`）。
- **订阅来源与业务角色解耦**：通过中性 ID（`provider-a` / `provider-b` / `provider-c`）映射 `automatic` / `manual` / `reserve` 角色；`render.py` 强制校验角色约束，拒绝仅承担 `manual`/`reserve` 角色（不属于 `automatic`）的订阅开启后台探活，且 `Claude` 不隐式回退到 `automatic`。
- **官方 MetaCubeX `.mrs` + `BundleMRS.7z`**：采用二进制 `.mrs` 规则集并支持离线包冷启动；内置国区游戏与厂商下载直连集合（`steam@cn`、`category-game-platforms-download@cn`、`nvidia@cn`、`microsoft@cn`、`apple-cn`）。
- **三端原生运行 + Zashboard**：桌面端统一官方稳定 Mihomo（`stack: mips`、`enhanced-mode: fake-ip`、原生 `tun.dns-mode`、回环 Controller 限制 CORS 并支持私有 `secret` 注入）配合 [Zashboard](https://github.com/Zephyruso/zashboard)，通过 `systemd` / `launchd` / WinSW 托管。
- **AI 出口隔离与条件 UDP 守卫**：利用 Mihomo 在节点不支持 UDP 时继续向下匹配的机制，在每个受管 AI 规则后紧跟同范围 `UDP REJECT`，防止 QUIC/UDP 泄露到其他出口或直连。

## 快速开始

1. 安装依赖：

   ```bash
   pip install -r requirements.txt
   ```

2. 将 `devices.example.yaml` 复制到本仓库**外部**的私有目录（例如 `../private/devices.local.yaml`），填入真实订阅链接、可选 Controller `secret` 及个人内网例外。

3. 生成各端配置（POSIX 下自动设为 `0600` 权限）：

   ```bash
   python3 render.py --devices ../private/devices.local.yaml --out-dir ./dist
   ```

4. 启动服务前先用本地 Mihomo 内核校验语法：

   ```bash
   mihomo -t -f ./dist/linux.yaml
   ```

5. 运行静态契约测试：

   ```bash
   python3 -m unittest discover -s tests
   ```

## 各平台部署与验收清单

- [Linux（`systemd`）](./deploy/linux/README.md)
- [macOS（`launchd` + 原生 `dns-mode: native`）](./deploy/macos/README.md)
- [Windows（WinSW 系统服务）](./deploy/windows/README.md)
- [OpenClash 网关](./deploy/openclash/README.md)

详细设计边界与取舍说明见 [`POLICY.md`](./POLICY.md)。

## 开源许可

本仓库自有脚本、模板与文档采用 [MIT](./LICENSE) 许可，不打包分发第三方规则库与内核二进制文件。
