# AGENTS.md

## Purpose

This repository provides a minimal, unified Mihomo configuration for native Linux, macOS, and Windows desktops, plus OpenClash gateways.

When asked to install, configure, migrate, update, or troubleshoot this project, adapt to the user's actual machine and network instead of blindly running example commands.

## Canonical Files

- `README.md` / `README.zh-CN.md`: user-facing overview and quick start.
- `POLICY.md`: routing architecture, group contracts, and design boundaries.
- `devices.example.yaml`: example provider roles and target devices.
- `base.yaml`: shared `.mrs` rulesets, rules, and region filters.
- `client.yaml`: shared desktop baseline (MIPS TUN, Fake-IP DNS, Zashboard, local fixed-egress listeners).
- `gateway.yaml`: shared OpenClash gateway baseline (Smart region groups).
- `render.py`: deterministic YAML generator.
- `deploy/<platform>/README.md`: platform installation, verification, update, and rollback commands.

Read the relevant files before making changes. Reuse `deploy/<platform>/README.md` instead of inventing separate installation steps.

## Deployment Workflow

### 1. Inspect the environment

Check:
- OS and CPU architecture.
- Available Python (`>= 3.10`; do not ask the user to upgrade Python just because CI uses 3.15).
- Installed Mihomo binary path and version (`>= v1.19.33`).
- Existing proxy apps (Clash Verge Rev, Mihomo Party, provider apps, OpenClash), system services, and active TUN interfaces.
- Existing config files, subscription URLs, custom User-Agent headers, fixed egress nodes, and LAN/VPN/IPv6/DNS exceptions.
- Whether the user is connected remotely (SSH/RDP) over a network that switching TUN/DNS could interrupt.

Reuse existing compatible binaries and packages whenever possible.

### 2. Prepare private configuration

Determine the user's starting point:
- **Migrating from an existing client**: inspect existing local configs to extract subscription URLs, headers/UA, fixed nodes, and LAN/VPN/DDNS exceptions.
- **Fresh setup**: ask for the user's Clash/Mihomo subscription URL(s) (usually found in their provider dashboard under "Import to Clash" or "Copy subscription URL").

Create or update a private `devices.local.yaml` **outside** this repository based on `devices.example.yaml`:
- A single subscription works out of the box (`automatic: [provider-a]`, `manual: [provider-a]`, `reserve: []`).
- Providers used **only** for `manual` or `reserve` roles must keep `health-check.enable: false`.
- Never commit subscription URLs, credentials, controller secrets, personal network exceptions, or rendered `dist/*.yaml` to git, and never print secrets/tokens in logs or final reports.
- Ask the user only for required inputs that cannot be discovered locally.

### 3. Render and validate

- Install `requirements.txt` in a local `.venv` (avoiding PEP 668 system Python conflicts) unless a compatible PyYAML is already available.
- Render only the requested target with `render.py --devices <path> --target <target>`.
- Prepare `BundleMRS.7z` (from `MetaCubeX/meta-rules-dat` releases) in the Mihomo HomeDir or confirm working bootstrap access **before** stopping any existing proxy.
- Validate with the installed Mihomo binary against the real HomeDir (`mihomo -t -d <HomeDir> -f <config.yaml>`).

### 4. Deploy safely

Follow `deploy/<platform>/README.md` (`linux`, `macos`, `windows`, or `openclash`):
- Back up any working config before replacing it.
- Avoid running two TUN or DNS managers at the same time.
- Establish a rollback path and ask for confirmation before switching network-critical services if the session could be interrupted.
- Do not disable or uninstall the previous working proxy until the new setup passes live verification.
- On OpenClash, preserve existing firewall, Dnsmasq, LAN bypass, and DHCP settings, and inspect OpenClash's generated runtime YAML rather than treating the rendered source as final.

### 5. Verify actual operation

`mihomo -t` only checks syntax and is not live verification. Verify as applicable:
- Service is active and survives restart.
- DNS resolution and normal browsing work.
- Domestic sites and supported CN downloads take `DIRECT`.
- Overseas traffic uses the proxy, and AI services hit their intended egress groups.
- LAN and VPN access still work.
- Zashboard opens at `http://127.0.0.1:9090/ui/` with loaded providers and rulesets.
- On macOS, verify TUN DNS registration and clean restoration on stop, network switching, Captive Portal, and sleep/wake before retiring any GUI client.
- On Windows, verify service startup, folder ACLs, TUN routing, and reboot persistence.
- On OpenClash, validate against the router's installed Smart binary and runtime config.

Never claim untested behavior has been verified.

### 6. Report concisely

Summarize:
- Installed versions and target deployed.
- Service status and config path.
- Zashboard URL (`http://127.0.0.1:9090/ui/`, natively hosted by Mihomo via `external-ui-url`) — remind the user they can manage proxies here and recommend installing it as a desktop web app (PWA: Chrome/Edge "Install app" or macOS Safari "Add to Dock") for a standalone app-like window.
- What was verified vs. what still needs manual checking.
- Exact commands to stop or roll back.
- **Multi-device reminder**: Whenever shared templates (`base.yaml`, `client.yaml`, `gateway.yaml`) were modified or updated on this machine, remind the user to re-render and redeploy on their other devices so every device stays consistent.

Never include subscription URLs, tokens, or secrets in the summary.

## Repository Maintenance

- Keep MetaCubeX `.mrs` as the primary ruleset source.
- Preserve the 5 gateway / 8 client visible group structure.
- Avoid adding template DSLs, wrapper daemons, or extra dependencies.
- Run `python3 -m unittest discover -s tests` and `mihomo -t` checks after changes.
