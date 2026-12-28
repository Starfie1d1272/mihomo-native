# Mihomo Native

[![CI](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml/badge.svg)](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Mihomo](https://img.shields.io/badge/Mihomo-%3E%3D%201.19.33-brightgreen)](https://github.com/MetaCubeX/mihomo/releases)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-8A2BE2)](./skills/mihomo/SKILL.md)

[简体中文](./README.md) | **English**

**Make agents understand Mihomo. Make Mihomo built for agents.**

Let AI agents configure proxies, switch nodes, and diagnose network issues: install **Mihomo Skill** alone to work alongside Clash Verge Rev / Clash Party / FlClash / OpenClash, or use [`AGENTS.md`](./AGENTS.md) with a coding agent to deploy a **native Mihomo system service + Zashboard**—starting automatically at boot with auto-updating subscriptions and rules, no desktop GUI required, and no need for an AI agent to stay running day-to-day.

## Two Entry Points

### Entry A: Install Mihomo Skill Only (Keep Your Existing Client)

Already using **Clash Verge Rev, Clash Party (Mihomo Party), FlClash, or OpenClash**? Install the bundled [`skills/mihomo/SKILL.md`](./skills/mihomo/SKILL.md) so an agent with local terminal access (Claude Code, Codex, Gemini CLI, OpenCode) can inspect, troubleshoot, and control Mihomo accurately:

```bash
npx skills add Starfie1d1272/mihomo-native --skill mihomo -g
```

> Without Node.js, copy the entire [`skills/mihomo/`](./skills/mihomo/) directory (including `SKILL.md`, `scripts/`, and `references/`) into `mihomo/` under your agent's global skills directory.

**What you can ask your agent right away:**
- "Check which egress node ChatGPT is using right now and whether UDP guards are active."
- "My Claude stream is hung—close only the stuck connection without restarting the core."
- "Provider delay tests succeed, yet my browser cannot load sites—check rules, DNS, and live chains."
- "Add a pinned local proxy port for my CLI / automation tool."

**Built-in operational guardrails:** Ownership-first and Controller API-first guidance (never overwrites GUI-generated runtime YAML or spawns a competing second core), mismatch circuit breaker (process ownership, config regeneration, Windows MSIX AppData redirection), metered-provider probe isolation guidance, and Zashboard 404 recovery.

### Entry B: Always-On Native Mihomo Deployment (Linux / macOS / Windows / OpenWrt)

No always-open desktop GUI needed—the proxy runs independently as a native OS service with trackable config and inspectable live state shared between you and your agent. No manual clone required; start in any coding agent session with local terminal access:

```text
Deploy or migrate this machine to Mihomo Native using AGENTS.md from https://github.com/Starfie1d1272/mihomo-native, reusing my existing subscriptions and settings where possible.
```

1. **Preflight**: Detect OS/arch, existing proxy clients (including all saved subscription profiles and custom overrides), local provider caches (redacted, no blind all-node probing), and network exceptions.
2. **Recommend first**: Propose a tailored plan with recommended defaults (core choice, subscription roles, AI routing, or fixed listeners) in one compact confirmation pass—never a multi-turn questionnaire bot.
3. **Validate, deploy & deliver offline recovery**: Validate with `mihomo -t`, swap atomically into your OS service manager (`systemd` / `launchd` / WinSW / OpenWrt `procd` / OpenClash) + Zashboard, and hand off a plain-language usage guide plus a local offline recovery entry.

## Day-to-Day Usage

- **Always-on without daily upkeep**: Starts automatically at boot and updates subscriptions and `.mrs` rulesets on schedule—no desktop client or active AI agent needed for daily browsing.
- **[Zashboard UI](https://github.com/Starfie1d1272/zashboard)**: Hosted by default from an independently maintained Zashboard, based on the archived upstream project (open `http://127.0.0.1:9090/ui/` on desktop, installable as a browser PWA). Closing the browser leaves the native background proxy service running uninterrupted.
- **Agent on demand**: Call on your agent only when you want to inspect egress, switch nodes, diagnose DNS/rule mismatches, or adjust routing.
- **Offline recovery**: Use the local control helper created during deployment to check status, start/stop, restart, or roll back even if the proxy is down and your agent is offline.

- **[Running History](deploy/running-history.md)** (optional): record proxy-group changes, existing health samples, and observation gaps with the browser closed. Authorized agents can query the recorder directly; it does not require the panel, change the core, or change routing.

## Preview (Zashboard)

| Proxy Groups & Fixed AI Egress | Overview & Latency Monitor |
| --- | --- |
| ![Zashboard Proxy Groups and Fixed AI Egress](./docs/images/zashboard-groups.png) | ![Zashboard Overview and Latency Monitor](./docs/images/zashboard-overview.png) |

**Live Routing Sankey (CN Direct / AI Split / Smart Adaptive Routing):**

![Zashboard Live Routing Sankey](./docs/images/zashboard-sankey.png)

## Architecture

```mermaid
flowchart LR
    A["Public templates (base / client / gateway / gateway-native.yaml)"] --> R["render.py (deterministic offline render)"]
    B["Private spec (devices.local.yaml · outside repo)"] --> R
    R --> C["Standard Mihomo YAML (no extra runtime)"]
    C --> D["Linux (systemd) / macOS (launchd) / Windows (WinSW)"]
    C --> E["OpenWrt Router (native procd / OpenClash)"]
    D --> F["Zashboard Web UI + Controller API"]
    E --> F
    G["AI Agent + skills/mihomo/SKILL.md"] --> F
```

## Key Capabilities

- **Minimal by default, full power on demand**:
  - **Single-airport minimal**: Renders a single visible group (`国外流量`) + `全网优选` (supporting both auto-selection and manual node picking) while preserving core AI classification and conditional UDP guards.
  - **Pure-manual / self-hosted nodes**: Setting `roles.automatic: []` emits zero hidden auto groups and zero background probes; `国外流量` selects your nodes directly.
  - **Opt-in advanced features**: Enable `regions`, `services` (merged `ai` or split `claude` / `openai` / `google` / `ai-general` / `youtube` / `tiktok`), conditional AI UDP guards, `fixed-egress` per-app loopback listeners, native `extra-proxy-groups`, native `dialer-proxy` chains, and `core: smart` whenever needed.
- **Strict auto-probe isolation**: `manual` / `reserve`-only providers must keep `health-check.enable: false`, enforced statically by `render.py` and unit tests.
- **Dual-core support**: Supports both official [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases) (`core: standard`, ideal for small/manual pools or package-manager updates) and [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`core: smart`, adaptive routing for larger or multi-provider pools)—chosen per device with one line (`render.py` uses backward-compatible client `standard` / gateway `smart` fallbacks only when both device-level and top-level `core` are omitted; see [`deploy/core-selection.md`](./deploy/core-selection.md)).
- **Clean multi-device sync**: Public templates stay completely separate from private subscriptions/secrets; track your personal `devices.local.yaml` in a private Git repo (see [`deploy/multi-device.md`](./deploy/multi-device.md)).

## Manual Setup & Platform Guides

1. Clone and install dependencies (Python `>= 3.10`):

   ```bash
   # Linux / macOS
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

   ```powershell
   # Windows PowerShell
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   py -3 -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```

2. Create your private spec **outside** this public repository (based on [`devices.example.yaml`](./devices.example.yaml)), fill in your real subscriptions, and remove unused example providers:

   ```bash
   # Linux / macOS
   mkdir -p ../mihomo-private
   cp devices.example.yaml ../mihomo-private/devices.local.yaml
   ```

   ```powershell
   # Windows PowerShell
   New-Item -ItemType Directory -Force ..\mihomo-private | Out-Null
   Copy-Item devices.example.yaml ..\mihomo-private\devices.local.yaml
   ```

3. Render your target config:

   ```bash
   # Linux / macOS
   .venv/bin/python render.py --devices ../mihomo-private/devices.local.yaml --target macos

   # Windows PowerShell
   .\.venv\Scripts\python render.py --devices ..\mihomo-private\devices.local.yaml --target windows
   ```

4. Follow your platform deployment guide:
   - [Linux (systemd)](./deploy/linux/README.md)
   - [macOS (launchd)](./deploy/macos/README.md)
   - [Windows (WinSW)](./deploy/windows/README.md)
   - [OpenWrt (Native Mihomo / procd)](./deploy/openwrt/README.md)
   - [OpenWrt (OpenClash)](./deploy/openclash/README.md)
   - [Core Selection Guide (Standard vs. Smart)](./deploy/core-selection.md)
   - [Multi-Device Private Sync](./deploy/multi-device.md)
   - [Routing Policy & Architecture (`POLICY.md`)](./POLICY.md)

> Development & contract tests: after editing public templates or `render.py`, run `.venv/bin/python -m unittest discover -s tests -v`.

## Baseline & Non-Goals

- **Routing baseline**: Designed for China mainland split-routing (direct domestic traffic plus CN mirrors for Steam, game platforms, NVIDIA, Microsoft, and Apple; overseas traffic proxied on demand) powered by official [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) `.mrs` rulesets.
- **Unofficial project**: Independent open-source configuration framework and Skill built on Mihomo—not an official MetaCubeX client or core fork.
- **Non-Goals**: Not a GUI client, not a subscription converter, not a custom template DSL, not a wrapper daemon, and never hosts proxy nodes or credentials.

## Related projects

- [Cexing](https://github.com/Starfie1d1272/Cexing): native proxy client for HarmonyOS.

## License

[MIT](./LICENSE)
