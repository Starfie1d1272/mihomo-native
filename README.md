# mihomo-unified-config

[简体中文](./README.zh-CN.md)

A minimal, unified [Mihomo](https://github.com/MetaCubeX/mihomo) reference configuration for native desktop clients (Linux, macOS, Windows) and OpenClash gateways, featuring multi-provider role decoupling, official MetaCubeX `.mrs` rulesets, and isolated AI service egress.

## Design Goals

- **Single source of truth**: Business rules, rule-providers, and shared proxy groups live once in `base.yaml`. Platform differences are isolated in `client.yaml`, `gateway.yaml`, and a small `devices.yaml`.
- **Minimal visible UI**: **5 visible proxy groups** on gateways, **8 visible groups** on desktop clients (5 business + 3 local loopback fixed-egress ports). Region auto-selection and AI auto-probe groups remain hidden.
- **Provider identity decoupled from role**: Neutral provider IDs (`provider-a`, `provider-b`, `provider-c`) map to functional roles (`automatic`, `manual`, `reserve`). Manual/reserve providers disable background health checks to avoid unnecessary traffic.
- **Official MetaCubeX `.mrs` + `BundleMRS.7z`**: Uses precompiled binary `.mrs` rulesets with `path-in-bundle` for offline cold-start reliability, including CN game/vendor download rules (`steam@cn`, `category-game-platforms-download@cn`, `nvidia@cn`, `microsoft@cn`, `apple-cn`).
- **Native desktop deployment**: Standardizes on official Mihomo (`tun.stack: mips`, `dns.enhanced-mode: fake-ip`, native `tun.dns-mode`) + [Zashboard](https://github.com/Zephyruso/zashboard) via `systemd` (Linux), `launchd` (macOS), and WinSW (Windows).
- **Isolated AI egress + conditional UDP guard**: Each managed AI rule is followed by an `AND,((RULE-SET,<name>),(NETWORK,UDP)),REJECT` guard so UDP/QUIC traffic never leaks to `MATCH` or `DIRECT` when a selected proxy has `udp: false`.

## Repository Layout

```text
mihomo-unified-config/
├── POLICY.md              # Architecture & behavioral contract
├── base.yaml              # Shared MRS rule-providers, rules, and region filters
├── client.yaml            # Shared desktop TUN (MIPS), Fake-IP DNS, Sniffer, listeners
├── gateway.yaml           # Shared OpenClash gateway overrides (Smart region groups)
├── devices.example.yaml   # Neutral example providers, roles, and 5 target devices
├── render.py              # Deterministic YAML renderer (PyYAML)
├── deploy/                # Platform service templates (systemd / launchd / WinSW / OpenClash)
└── tests/                 # Behavioral contract tests
```

## Quick Start

1. Install PyYAML:

   ```bash
   pip install -r requirements.txt
   ```

2. Keep your private config **outside** this public repository (for example, `../private/devices.local.yaml` copied from `devices.example.yaml`) and fill in your real subscription URLs and local network overrides.

3. Render configs for your devices:

   ```bash
   python3 render.py --devices ../private/devices.local.yaml --out-dir ./dist
   ```

4. Validate with your Mihomo binary before deploying:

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
