# Mihomo Native

[![CI](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml/badge.svg)](https://github.com/Starfie1d1272/mihomo-native/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Mihomo](https://img.shields.io/badge/Mihomo-%3E%3D%201.19.33-brightgreen)](https://github.com/MetaCubeX/mihomo/releases)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-8A2BE2)](./skills/mihomo/SKILL.md)

[简体中文](./README.md) | **English**

**Agent-native · Skill-powered · Always-on** — a **Mihomo operational Skill and cross-platform native service configuration framework** built for the AI Agent era.

Skip bloated desktop proxy GUIs, silent config overwrites, and black-box failures: install **Mihomo Skill** alone to let your AI agent safely operate Clash Verge Rev / Clash Party / FlClash / OpenClash, or use [`AGENTS.md`](./AGENTS.md) with your coding agent to deploy a clean, white-box, always-on **native Mihomo system service + Zashboard**.

## Two Entry Points

### Entry A: Install Mihomo Skill Only (Keep Your Existing Client)

Already using **Clash Verge Rev, Clash Party (Mihomo Party), FlClash, or OpenClash**? Install the bundled [`skills/mihomo/SKILL.md`](./skills/mihomo/SKILL.md) so Claude Code, Codex, Gemini CLI, or OpenCode can inspect, troubleshoot, and control Mihomo safely:

```bash
npx skills add Starfie1d1272/mihomo-native --skill mihomo -g
```

> Without Node.js, copy [`skills/mihomo/SKILL.md`](./skills/mihomo/SKILL.md) directly into your agent's global skills directory.

**What you can ask your agent right away:**
- "Check which egress node ChatGPT is using right now and whether UDP guards are active."
- "My Claude stream is hung—close only the stuck connection without restarting the core."
- "Provider delay tests succeed, yet my browser cannot load sites—check rules, DNS, and live chains."
- "Add a pinned local proxy port for my CLI / automation tool."

**Built-in safety guardrails:** Ownership-first and Controller API-first operation (never overwrites GUI-generated runtime YAML or spawns a competing second core), mismatch circuit breaker (process ownership, config regeneration, Windows MSIX AppData redirection), zero-probe protection for metered providers, and Zashboard 404 recovery.

### Entry B: Always-On Native Mihomo Deployment

No manual clone required—start in any Claude Code, Codex, Gemini CLI, or OpenCode session pointing at [`AGENTS.md`](./AGENTS.md):

```text
Deploy or migrate this machine to Mihomo Native using AGENTS.md from https://github.com/Starfie1d1272/mihomo-native, reusing my existing subscriptions and settings where possible.
```

1. **Preflight**: Detect OS/arch, existing proxy clients, local provider caches (redacted, zero secret leakage, no blind all-node probing), and network exceptions.
2. **Recommend first**: Propose a lean configuration tailored to your real inventory (single-airport auto + manual picking, pure-manual/self-hosted nodes, multi-provider AI isolation, optional fixed listeners, or Smart core) without turning into a questionnaire bot.
3. **Deploy safely with offline recovery**: Validate with `mihomo -t`, swap atomically into your OS service manager (`systemd` / `launchd` / WinSW / OpenClash) + Zashboard, and deliver a lightweight local offline recovery helper and rollback path.

## Day-to-Day Usage

- **Zashboard UI**: Open `http://127.0.0.1:9090/ui/` on desktop (installable as a browser PWA). Closing the browser leaves the native background proxy service running uninterrupted.
- **Agent-driven ops**: Ask your agent anytime to inspect egress, switch nodes, diagnose DNS/rule mismatches, or update configs safely.
- **Offline recovery**: Use the bundled local control helper to check status, start/stop, restart, or roll back even without internet access or an active agent.

## Architecture

```mermaid
flowchart LR
    A["Public templates (base / client / gateway.yaml)"] --> R["render.py (deterministic offline render)"]
    B["Private spec (devices.local.yaml · outside repo)"] --> R
    R --> C["Standard Mihomo YAML (zero custom DSL)"]
    C --> D["Linux (systemd) / macOS (launchd) / Windows (WinSW)"]
    C --> E["OpenWrt Router (OpenClash)"]
    D --> F["Zashboard Web UI + Controller API"]
    E --> F
    G["AI Agent + skills/mihomo/SKILL.md"] --> F
```

## Key Capabilities

- **Minimal by default, full power on demand**:
  - **Single-airport minimal**: Renders a single visible group (`国外流量`) + `全网优选` while preserving core AI classification and conditional UDP guards.
  - **Pure-manual / self-hosted nodes**: Setting `roles.automatic: []` emits zero hidden auto groups and zero background probes; `国外流量` selects your nodes directly.
  - **Opt-in advanced features**: Enable `regions`, `services` (merged `ai` or split `claude` / `openai` / `google` / `ai-general` / `youtube` / `tiktok`), conditional AI UDP guards, `fixed-egress` loopback listeners, native `extra-proxy-groups`, native `dialer-proxy` chains, and `core: smart` whenever needed.
- **Strict zero-probe boundary**: `manual` / `reserve`-only providers must keep `health-check.enable: false`, enforced statically by `render.py` and unit tests.
- **Orthogonal dual-core support**: Official [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases) (`core: standard`) defaults on desktops; [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`core: smart`) defaults on gateways—switchable per device with one line (see [`deploy/core-selection.md`](./deploy/core-selection.md)).
- **Clean multi-device sync**: Public templates stay completely separate from private subscriptions/secrets; track your personal `devices.local.yaml` in a private Git repo (see [`deploy/multi-device.md`](./deploy/multi-device.md)).

## Manual Setup & Platform Guides

1. Clone and set up a Python virtual environment (Python `>= 3.10`):

   ```bash
   git clone https://github.com/Starfie1d1272/mihomo-native.git
   cd mihomo-native
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

2. Create your private spec **outside** this public repository (based on [`devices.example.yaml`](./devices.example.yaml)):

   ```bash
   mkdir -p ../mihomo-private
   cp devices.example.yaml ../mihomo-private/devices.local.yaml
   ```

3. Render your target and run contract tests:

   ```bash
   .venv/bin/python render.py --devices ../mihomo-private/devices.local.yaml --target macos
   .venv/bin/python -m unittest discover -s tests -v
   ```

4. Follow your platform deployment guide:
   - [Linux (systemd)](./deploy/linux/README.md)
   - [macOS (launchd)](./deploy/macos/README.md)
   - [Windows (WinSW)](./deploy/windows/README.md)
   - [OpenWrt (OpenClash)](./deploy/openclash/README.md)
   - [Core Selection Guide (Standard vs. Smart)](./deploy/core-selection.md)
   - [Multi-Device Private Sync](./deploy/multi-device.md)
   - [Routing Policy & Architecture (`POLICY.md`)](./POLICY.md)

## Baseline & Non-Goals

- **Routing baseline**: Designed for China mainland split-routing (direct domestic traffic plus CN mirrors for Steam, game platforms, NVIDIA, Microsoft, and Apple; overseas traffic proxied on demand) powered by official [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) `.mrs` rulesets.
- **Non-Goals**: Not a GUI client, not a subscription converter, not a custom template DSL, not a wrapper daemon, and never hosts proxy nodes or credentials.

## License

[MIT](./LICENSE)
