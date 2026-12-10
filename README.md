# Mihomo Native

**Always-on proxy. Native services. Agent-first.**

[简体中文](./README.zh-CN.md) · [Architecture & Policy](./POLICY.md) · [Core Selection](./deploy/core-selection.md) · [Agent Guide (`AGENTS.md`)](./AGENTS.md) · [Ops Skill (`skills/mihomo/SKILL.md`)](./skills/mihomo/SKILL.md)

An out-of-the-box, always-on proxy setup built on [Mihomo](https://github.com/MetaCubeX/mihomo) for Linux, macOS, Windows, and OpenWrt routers—not an official MetaCubeX client or core fork, just clean native system services, intelligent routing, and Agent-assisted deployment.

Domestic sites and downloads prefer direct connections while overseas traffic and AI services route automatically. Subscriptions and rulesets auto-update in the background, [Zashboard](https://github.com/Zephyruso/zashboard) opens on demand, and optional local shortcuts let you recover anytime without an active GUI client.

## Highlights

- **Always-on intelligent routing** — Designed for 24/7 use: domestic traffic and CN download CDNs (Steam, NVIDIA, Microsoft, Apple) prefer `DIRECT`, while overseas sites and AI services route automatically with auto-updating subscriptions and `.mrs` rulesets.
- **Agent-first, out of the box** — Let a local coding agent inspect your environment, migrate existing subscriptions, recommend a core, deploy native services, and handle ongoing diagnostics—no hand-writing complex YAML rules from scratch.
- **Native services, on-demand UI** — Mihomo runs as a lightweight OS service (`systemd`, `launchd`, WinSW) and hosts Zashboard locally at `http://127.0.0.1:9090/ui/`. Closing the dashboard never stops your proxy.
- **Choice of proxy core** — Desktops support both official **Standard Mihomo** (`url-test`) and **Mihomo Smart** (live-traffic adaptive selection) with the same rules, DNS, fixed-egress groups, and Zashboard UI.
- **Configuration as Code** — Shared routing policies (`base.yaml`) stay separated from your private subscriptions and per-device overrides across desktops and OpenClash gateways, with clean version history and rollback.
- **AI & multi-provider ready** — Independent egress selection for Claude, ChatGPT/Codex, Google, and other AI services (with conditional UDP guards), 8 visible desktop groups (5 on gateways), and support for single subscriptions, local node files (`file`/`inline`), or mixed automatic + manual-only pools.

## Choose Your Core

Desktop targets support both official Mihomo and Mihomo Smart via an optional per-device `core` field (`standard` by default on desktops, `smart` on gateways):

- **Standard Mihomo** ([MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases)): official stable releases with latency-based `url-test` selection—simple, predictable, and easy to keep updated via system package managers.
- **Mihomo Smart** ([vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha)): rolling Alpha builds that adapt node selection using live connection quality, target networks (ASN), and optional `policy-priority` weights.

Both cores share the same routing rules, DNS policy, fixed-egress groups, and Zashboard workflow, while automatic node selection and some protocol-capability checks (such as UDP) follow the chosen core. During first-time deployment, your agent inspects the current setup, explains both options, and lets you choose before making changes. See [`deploy/core-selection.md`](./deploy/core-selection.md).

## Quick Start

### Option 1: Deploy with an AI Agent (Recommended)

Send this prompt to Codex, Claude Code, Gemini CLI, Cursor, or any coding agent with local terminal access:

```text
Read the following guide and help me deploy or migrate to mihomo-native on this machine. Reuse my existing proxy config or subscriptions where possible, verify live operation, and keep a working rollback path.

https://raw.githubusercontent.com/Starfie1d1272/mihomo-native/main/AGENTS.md
```

Four starting points are supported:
- **Existing private config repo (new device)**: if you already keep `devices.local.yaml` in a private Git repository from another machine, mention its repo URL so the agent clones and reuses your subscriptions and roles directly.
- **Existing proxy client** (Clash Verge Rev, Mihomo Party, provider-supplied clients, OpenClash): the agent inspects existing configs and subscription metadata to migrate providers, custom headers, and local network exceptions.
- **Existing local config or node file**: if you only have a static Clash YAML without a subscription URL, Mihomo's native `file` or `inline` provider works directly—no subscription converter needed.
- **Starting fresh**: copy your Clash/Mihomo subscription URL from your provider's dashboard and provide it when prompted.

### Option 2: Manual Deployment

**Requirements**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) `>= v1.19.33`, **Python 3.10+** (CI runs on 3.15; no need to upgrade your system Python), and a Clash/Mihomo subscription URL or local node YAML.

1. **Clone the repository**

   ```bash
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   ```

2. **Create a virtual environment and install PyYAML** (avoids PEP 668 system Python errors)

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

3. **Prepare your private config outside this repo**

   Copy `devices.example.yaml` to a private path (for example `../private/devices.local.yaml`) and fill in your provider(s).

   **Single subscription example** (delete the unused `provider-b` and `provider-c` entries under `providers:`):
   ```yaml
   roles:
     automatic: [provider-a]
     manual: [provider-a]
     reserve: []
   ```

   **Local node file example** (no subscription URL required; `path` is relative to Mihomo's HomeDir and contains a standard `proxies:` list; alternatively use `type: inline` with a `payload:` list):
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

   *(Note: if your provider does not include JP/US/DE nodes, adjust `region-filters` in your private config to match real available regions rather than mapping unrelated regions onto fixed-country egress names.)*

4. **Render only the target you need**

   Linux / macOS (use `--target macos` on macOS):
   ```bash
   .venv/bin/python render.py \
     --devices ../private/devices.local.yaml \
     --target linux
   ```

   Windows (PowerShell):
   ```powershell
   .\.venv\Scripts\python.exe render.py `
     --devices ..\private\devices.local.yaml `
     --target windows
   ```

   Available targets: `linux`, `macos`, `windows`, `gateway-home`, `gateway-dorm`. Rendered files are written atomically via `tempfile.mkstemp` (`0600` on POSIX).

5. **Follow your platform guide to install, validate, and start the service**

| Platform | Runtime | Deployment Guide |
| --- | --- | --- |
| Linux | Native Mihomo + `systemd` | [`deploy/linux/README.md`](./deploy/linux/README.md) |
| macOS | Native Mihomo + `launchd` (`dns-mode: native`) | [`deploy/macos/README.md`](./deploy/macos/README.md) |
| Windows | Native Mihomo + WinSW (v2.14.2+) | [`deploy/windows/README.md`](./deploy/windows/README.md) |
| OpenWrt Router | OpenClash (Smart core) | [`deploy/openclash/README.md`](./deploy/openclash/README.md) |

## Managing Proxies (Zashboard)

Once Mihomo is running on desktop, open the local dashboard:

[`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/)

Zashboard is downloaded and hosted automatically by Mihomo via `external-ui-url`—no separate installation is needed. You can switch nodes, manage groups, inspect live connections, and refresh subscriptions here.

For quick daily access, install it as a desktop web app (PWA): use Chrome/Edge **Install app**, or **File → Add to Dock** in Safari on macOS. Closing the dashboard window does not stop the Mihomo system service. *(On OpenClash gateways, open the dashboard at your router's configured OpenClash controller address.)*

### Daily Controls

Use Zashboard to switch nodes, change routing mode, or toggle TUN on the fly (runtime changes do not modify your YAML and reset to configured defaults on reload or restart):

- **Rule mode**: recommended default—applies domestic direct, AI egress, and automatic region routing.
- **Global / Direct mode**: temporarily bypasses ordinary routing rules for general traffic; fixed-egress listeners bound to specific proxy groups stay independent.
- **Toggle TUN off**: stops transparent system proxying while keeping explicit local proxy listeners and Zashboard active.
- **Stop or start Mihomo completely**: use your platform's system service manager (see your platform guide); stopping the service also stops local proxy ports and Zashboard.
- **Optional local quick control**: after deployment, you can ask your agent to create a lightweight local shell command (such as `proxy on`, `proxy off`, `proxy restart`, `proxy status`—not a bundled CLI or background daemon) wrapping your OS service manager so you can stop or recover the proxy offline even if the network or an online agent is unavailable.

## Manage Your Proxy with an Agent

In addition to Zashboard, you can use Codex, Claude Code, Cursor, Gemini CLI, DSH, Hermes, or other coding agents to inspect and maintain your proxy setup from any workspace.

The included Mihomo Skill (`skills/mihomo/SKILL.md`) covers service health, DNS and routing diagnostics, egress selection, hung long-connection recovery, and configuration updates.

Install it at user scope so it is available across all your projects:

```bash
npx skills add Starfie1d1272/mihomo-native --skill mihomo -g
```

Then ask your agent naturally:
- Check which node Claude is currently using.
- Find out why GitHub Release downloads are slow.
- Check whether Steam downloads are routed directly.
- Diagnose my DNS and routing configuration.
- Update my local `mihomo-native` setup.

If you deploy with an agent, you can also ask it to install the skill during setup (without requiring Node.js if your agent has its own skill directory). The skill requires no background service and is not a Mihomo runtime dependency. When sharing exported deployment logs, redact subscription URLs, proxy credentials, and controller secrets.

## Managing Multiple Devices

If you use this setup across multiple desktops or OpenClash routers, keep your personal `devices.local.yaml` in a separate private Git repository alongside these shared public templates.

This gives you version history and rollback for your subscriptions, preferred egress nodes, and device-specific settings. Desktops can pull and render updates independently, while OpenClash routers can receive rendered configs from a main machine. Your coding agent can also help set up the private repo and apply updates to affected devices.

See [`deploy/multi-device.md`](./deploy/multi-device.md) for layout, secret-handling options, and update workflows.

## Day-to-Day Updates

Routine node and ruleset updates happen automatically inside Mihomo—you only re-run `render.py` when changing templates or private device settings:

| What updates | How it updates |
| --- | --- |
| **Subscriptions (nodes)** | Automatically refreshed by Mihomo's HTTP `proxy-providers` (default 1h). |
| **MRS Rulesets** | Automatically refreshed by Mihomo's `rule-providers` (default 24h). |
| **Shared template or private config** | Pull updates from the relevant public or private repository (`git pull --ff-only`), re-run `render.py --devices <private-spec> --target <device>`, run `<target-mihomo> -t`, apply config, and reload or restart the service (**repeat on other affected devices**). |
| **Mihomo binary** | System package manager (`pacman`, `brew`, etc.) or [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases) for Standard; [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) for Smart (see [`deploy/core-selection.md`](./deploy/core-selection.md)). |
| **Agent Skill** | `npx skills update mihomo -g` (or re-copy `skills/mihomo/SKILL.md` to your user skills directory). |

## Architecture, Testing & License

- **Design & behavioral contracts**: [`POLICY.md`](./POLICY.md)
- **Contract tests**:

  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

- **License**: [MIT](./LICENSE) — covers only the templates, scripts, and docs in this repository. Third-party rulesets and Mihomo binaries are not bundled.
