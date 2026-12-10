# mihomo-unified-config

[简体中文](./README.zh-CN.md)

A minimal, unified [Mihomo](https://github.com/MetaCubeX/mihomo) reference configuration for native desktop clients (Linux, macOS, Windows) and OpenClash gateways, featuring multi-provider role decoupling, official MetaCubeX `.mrs` rulesets, and isolated AI service egress.

## Design Goals

- **Single source of truth**: Business rules, `.mrs` rule-providers, and region regexes live in `base.yaml`, while shared proxy-group topology is assembled deterministically in `render.py`. Platform differences are isolated in `client.yaml`, `gateway.yaml`, and a small `devices.yaml`.
- **Minimal visible UI**: **5 visible proxy groups** on gateways, **8 visible groups** on desktop clients (5 business + 3 local loopback fixed-egress ports). All 7 hidden region/AI auto-selection groups enforce `empty-fallback: REJECT` to prevent silent fallback to `COMPATIBLE` (`DIRECT`).
- **Provider identity decoupled from role**: Neutral provider IDs (`provider-a`, `provider-b`, `provider-c`) map to functional roles (`automatic`, `manual`, `reserve`). `render.py` enforces role boundaries and rejects `manual`/`reserve`-only providers with background health checks enabled.
- **Official MetaCubeX `.mrs` + `BundleMRS.7z`**: Uses precompiled binary `.mrs` rulesets with `path-in-bundle` for offline cold-start reliability, including CN game/vendor download rules (`steam@cn`, `category-game-platforms-download@cn`, `nvidia@cn`, `microsoft@cn`, `apple-cn`).
- **Native desktop deployment**: Standardizes on official Mihomo (`tun.stack: mips`, `dns.enhanced-mode: fake-ip`, native `tun.dns-mode`, loopback controller with restricted CORS and optional secret) + [Zashboard](https://github.com/Zephyruso/zashboard) via `systemd` (Linux), `launchd` (macOS), and WinSW (Windows).
- **Isolated AI egress + conditional UDP guard**: Each managed AI rule is followed by an `AND,((RULE-SET,<name>),(NETWORK,UDP)),REJECT` guard so UDP/QUIC traffic never leaks to `MATCH` or `DIRECT` when a selected proxy has `udp: false`.

## Repository Layout

```text
mihomo-unified-config/
├── POLICY.md              # Architecture & behavioral contract
├── base.yaml              # Shared MRS rule-providers, rules, and region filters
├── client.yaml            # Shared desktop TUN (MIPS), Fake-IP DNS, Sniffer, listeners
├── gateway.yaml           # Shared OpenClash gateway overrides (Smart region groups)
├── devices.example.yaml   # Neutral example providers, roles, and 5 target devices
├── render.py              # Deterministic YAML renderer + proxy-group builder (PyYAML)
├── deploy/                # Platform service templates (systemd / launchd / WinSW / OpenClash)
└── tests/                 # Static contract & regression tests
```

## Quick Start

1. Install PyYAML:

   ```bash
   pip install -r requirements.txt
   ```

2. Keep your private config **outside** this public repository (for example, `../private/devices.local.yaml` copied from `devices.example.yaml`) and fill in your real subscription URLs, optional controller `secret`, and local network overrides.

3. Render configs for your devices (rendered with `0600` permissions on POSIX):

   ```bash
   python3 render.py --devices ../private/devices.local.yaml --out-dir ./dist
   ```

4. Validate with your Mihomo binary **before** starting or reloading services:

   ```bash
   mihomo -t -f ./dist/linux.yaml
   ```

5. Run contract tests:

   ```bash
   python3 -m unittest discover -s tests
   ```

## Platform Deployment

See platform-specific setup and verification checklists in [`deploy/`](./deploy/):

- [Linux (`systemd`)](./deploy/linux/README.md)
- [macOS (`launchd` + native `dns-mode`)](./deploy/macos/README.md)
- [Windows (WinSW)](./deploy/windows/README.md)
- [OpenClash Gateways](./deploy/openclash/README.md)

## License

[MIT](./LICENSE) — covers only the configuration templates, scripts, and documentation in this repository. Third-party rulesets and Mihomo binaries are not bundled.
