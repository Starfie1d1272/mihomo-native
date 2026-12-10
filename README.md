# mihomo-unified-config

**One clean config for every device — native Mihomo on desktop, OpenClash on routers, managed via Zashboard.**

[简体中文](./README.zh-CN.md) · [Architecture & Policy](./POLICY.md) · [Agent Guide (`AGENTS.md`)](./AGENTS.md)

## Why use this instead of Clash Verge or airport apps?

Most desktop proxy apps (Clash Verge Rev, Mihomo Party, or provider-branded Electron clients) bundle a full GUI wrapper around the exact same Mihomo core just to manage subscriptions, toggle TUN, and render a dashboard. If you run more than one machine, you end up maintaining diverging YAML overrides, hand-patched Merge scripts, and 30+ noisy proxy groups across Linux, macOS, Windows, and OpenWrt.

Modern Mihomo (`>= v1.19.33`) already ships with the `mips` TUN stack, native system DNS management (`tun.dns-mode`), and built-in web UI hosting ([Zashboard](https://github.com/Zephyruso/zashboard)). This repo turns that into a lightweight, version-controlled setup:

- **Zero GUI wrapper overhead**: Mihomo runs natively as a system service (`systemd` / `launchd` / WinSW), and natively downloads and hosts [Zashboard](https://github.com/Zephyruso/zashboard) at `http://127.0.0.1:9090/ui/`—install it as a browser PWA ("Install app" / "Add to Dock") for a standalone desktop icon with zero background Electron footprint.
- **One source of truth, zero config drift**: Maintain one set of routing rules in `base.yaml` across Linux, macOS, Windows, and OpenClash gateways instead of hand-patching diverging Merge scripts on each machine (each device still re-renders and redeploys when you update the shared template).
- **Clean, opinionated routing out of the box**: Only **8 visible groups** on desktop (**5** on gateways), dedicated egress isolation for Claude / ChatGPT / Google / AI services (including UDP guards so QUIC never leaks), and direct routing for CN game & vendor CDNs (Steam, NVIDIA, Microsoft, Apple).
- **Single or multi-provider ready**: Works with one subscription out of the box, or cleanly separates unlimited auto-tested providers from pay-as-you-go manual nodes with zero background health-check waste.
- **Agent-first deployment**: Let a local coding agent handle OS detection, config migration, validation, and verification—or follow the complete manual steps below.

## Quick Start

### Option 1: Deploy with an AI Agent (Recommended)

Paste this prompt into Claude Code, Codex, Gemini CLI, Cursor, or any coding agent with local terminal access:

```text
Read the following deployment guide and help me install or migrate to mihomo-unified-config on my current system. Inspect my existing proxy setup (or ask for my subscription URL if starting fresh), verify the deployment, and preserve a working rollback path.

https://raw.githubusercontent.com/Starfie1d1272/mihomo-unified-config/main/AGENTS.md
```

The agent will handle both starting paths automatically:
- **Already using Clash Verge / Mihomo / an airport app?** It can extract your existing subscription URLs, custom headers, and local network exceptions while keeping your current client as a rollback until verified.
- **Starting fresh?** Grab your Clash/Mihomo subscription URL from your provider's dashboard (usually labeled *Copy Clash Subscription* or *Import to Clash*) and hand it to the agent when asked.

### Option 2: Manual Deployment

**Requirements**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) `>= v1.19.33`, **Python 3.10+** (CI runs on 3.15, no need to upgrade your system Python), and at least one Clash/Mihomo subscription URL.

1. **Clone the repository**

   ```bash
   git clone https://github.com/Starfie1d1272/mihomo-unified-config.git
   cd mihomo-unified-config
   ```

2. **Create a virtual environment and install PyYAML** (avoids PEP 668 system Python errors on Arch/Debian/macOS)

   Linux / macOS:
   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   Windows (PowerShell):
   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. **Create your private config outside this repo**

   Copy `devices.example.yaml` to a private path (for example `../private/devices.local.yaml`) and replace the example URL with your subscription URL from your provider dashboard.

   **Only have one subscription?** You don't need three providers—just map the same provider to both `automatic` and `manual` and delete the other two:

   ```yaml
   roles:
     automatic: [provider-a]
     manual: [provider-a]
     reserve: []
   ```

   *(Note: any provider in `automatic` runs background latency checks; split `manual`/`reserve` into a separate provider only if you have a pay-as-you-go subscription you want to keep strictly probe-free.)*

4. **Render only the target you need**

   ```bash
   .venv/bin/python render.py \
     --devices ../private/devices.local.yaml \
     --target linux
   ```

   Available targets: `linux`, `macos`, `windows`, `gateway-home`, `gateway-dorm`. Rendered files are written atomically with `0600` permissions on POSIX.

5. **Follow your platform guide to install, validate, and start the service**

| Platform | Runtime | Deployment Guide | Status |
| --- | --- | --- | --- |
| Linux | Native Mihomo + `systemd` | [`deploy/linux/README.md`](./deploy/linux/README.md) | Config validated in CI; ready for live rollout |
| macOS | Native Mihomo + `launchd` (`dns-mode: native`) | [`deploy/macos/README.md`](./deploy/macos/README.md) | Config validated in CI; verify DNS/sleep checklist before retiring GUI |
| Windows | Native Mihomo + WinSW (v2.14.2+) | [`deploy/windows/README.md`](./deploy/windows/README.md) | Config validated in CI; ready for live rollout |
| OpenWrt Router | OpenClash (Smart core) | [`deploy/openclash/README.md`](./deploy/openclash/README.md) | Verify with router Smart binary (`clash_meta -t`) |

6. **Open Zashboard (and optionally install it as a desktop app)**

   Mihomo natively downloads and serves [Zashboard](https://github.com/Zephyruso/zashboard) via `external-ui-url`—no separate UI installation is needed. Open [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) in your browser to inspect connections, pick fixed egress nodes, and switch proxy groups.

   **Tip**: Zashboard supports PWA. Use Chrome/Edge **Install app** or macOS Safari **File → Add to Dock** to pin `http://127.0.0.1:9090/ui/` as a standalone desktop app window.

## Day-to-Day Updates

You do **not** need to re-run `render.py` for routine updates—each layer updates independently:

| What updates | How it updates |
| --- | --- |
| **Subscriptions (nodes)** | Automatically refreshed by Mihomo's HTTP `proxy-providers` (every 1h by default). |
| **MRS Rulesets** | Automatically refreshed by Mihomo's `rule-providers` (every 24h). |
| **This config template** | `git pull`, re-run `render.py --target <device>`, run `mihomo -t`, copy config, restart service (**repeat on your other devices** to keep them aligned). |
| **Mihomo binary** | System package manager (`pacman`, `brew`, etc.) or [GitHub Releases](https://github.com/MetaCubeX/mihomo/releases). |

## Architecture, Testing & License

- **Design details & routing contracts**: see [`POLICY.md`](./POLICY.md) for the full breakdown of the 3-layer proxy-group design, DNS split-horizon rules, conditional UDP guards, and security boundaries.
- **Development & contract tests**:

  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

- **License**: [MIT](./LICENSE) — covers only the templates, scripts, and docs in this repository. Third-party rulesets and Mihomo binaries are not bundled.
