# AGENTS.md

## Purpose

This repository provides a clean, version-controlled Mihomo setup for native Linux, macOS, and Windows desktops, plus OpenClash gateways.

When asked to install, configure, migrate, update, or troubleshoot this project, adapt to the user's actual machine and network instead of blindly running example commands.

## Canonical Files

- `README.md` / `README.zh-CN.md`: user-facing overview and quick start.
- `POLICY.md`: routing architecture, group contracts, and design boundaries.
- `devices.example.yaml`: annotated device & provider schema (decision guide for private configs).
- `base.yaml`: shared `.mrs` rulesets, rules, and region filters.
- `client.yaml`: shared desktop baseline (MIPS TUN, Fake-IP DNS, Zashboard, local fixed-egress listeners).
- `gateway.yaml`: shared OpenClash gateway baseline (Smart region groups).
- `render.py`: deterministic YAML generator (maps optional per-device `core: standard | smart`).
- `deploy/core-selection.md`: Standard vs. Smart core comparison, install sources, upgrade safety, and switching guide.
- `deploy/<platform>/README.md`: platform installation, verification, update, and rollback commands.
- `skills/mihomo/SKILL.md`: operational skill for diagnostics, Controller APIs, and Smart/TUN maintenance.

Read the relevant files before making changes. Reuse `deploy/<platform>/README.md` instead of inventing separate installation steps.

## Deployment Workflow

### 1. Load repository knowledge & inspect the environment (Preflight)

First locate an existing local checkout of `mihomo-unified-config`; if none exists, clone `https://github.com/Starfie1d1272/mihomo-unified-config.git` to a sensible workspace directory.

Before running preflight checks, making recommendations, or verifying live operation, **read these three repository files into context**:
- `skills/mihomo/SKILL.md` (Controller APIs, diagnostic rules, and TUN/Smart pitfalls—needed even before the user installs the skill globally).
- `deploy/core-selection.md` (Standard vs. Smart trade-offs, installation sources, and upgrade boundaries).
- `devices.example.yaml` (annotated configuration options and provider-role contracts).

Then automatically inspect the machine (do **not** ask the user facts you can discover locally):
- OS and CPU architecture.
- Available Python (`>= 3.10`; do not ask the user to upgrade Python just because CI uses 3.15).
- Installed Mihomo binary path, installation channel (distro package, Homebrew, manual binary), and version (`>= v1.19.33`, noting whether it is official standard or `alpha-smart`).
- Existing proxy apps (Clash Verge Rev, Mihomo Party, provider-supplied clients, OpenClash), system services, and active TUN interfaces.
- Existing config files, subscription URLs or local node lists, custom User-Agent headers, fixed egress nodes, local proxy listeners (e.g. `mixed-port: 7890`), and LAN/VPN/IPv6/DNS exceptions.
- Whether the user is connected remotely (SSH/RDP) over a network that switching TUN/DNS could interrupt.

Reuse existing compatible binaries and packages whenever possible.

### 2. Summarize findings & confirm key choices (First-time deployment / migration only)

Skip this questionnaire during routine config updates, troubleshooting, or when the user has already stated all preferences explicitly.

For first-time deployments or migrations, present a brief preflight summary (what was detected, what can be reused, what will be replaced) with a concrete recommendation for this machine, then ask **only the unresolved decisions in one compact message**:
1. **Core choice** (skip if already specified): **Standard Mihomo** (`core: standard`, official stable + `url-test`, package-manager friendly; default recommendation for simple maintenance) vs. **Mihomo Smart** (`core: smart`, adaptive live-traffic selection + optional `policy-priority`, rolling Alpha builds).
2. **Migration scope** (skip on fresh installs or if already specified): smooth migration preserving detected listeners (`mixed-port: 7890`, etc.) and LAN/VPN exceptions vs. clean new defaults.
3. **Subscription roles & fixed egress** (only when multiple subscriptions or ambiguous roles are detected; skip for single-subscription setups): confirm which provider(s) feed `automatic` vs. `manual`/`reserve` and whether to keep detected fixed egress nodes.

Once the user chooses, proceed directly through rendering, validation, deployment, and verification without asking for confirmation before every individual step (except before interrupting an active remote SSH/RDP session).

### 3. Prepare private configuration

Support all three starting points:
- **Existing proxy client**: inspect existing configs and profile metadata to extract subscription URLs, custom headers, fixed nodes, and LAN/VPN/DDNS exceptions.
- **Existing local config or node YAML**: if no subscription URL is available, reuse Mihomo's native `file` (path relative to Mihomo HomeDir, containing a `proxies:` list) or `inline` (`payload:`) proxy-provider directly rather than building a converter.
- **Fresh setup**: ask for the user's Clash/Mihomo subscription URL(s) from their provider dashboard only when none can be discovered locally.

Create or update a private `devices.local.yaml` **outside** this repository based on `devices.example.yaml`:
- Set `core: smart` (or `core: standard`) explicitly on the target device when overriding the platform default, and keep the installed binary aligned with that choice.
- Prefer extracting or transforming sensitive subscription fields via a local script or tool rather than pulling full raw credentials into model context and session logs when practical. Keep private specs, backups, and temporary rendered files restricted (`0600` on POSIX).
- During migration, preserve existing local proxy listeners (such as `mixed-port: 7890`) and other externally used interfaces via per-device overrides unless the user chose to retire them.
- A single provider may serve both `automatic` and `manual` roles (`automatic: [provider-a]`, `manual: [provider-a]`, `reserve: []`)—remove unused example providers so Mihomo does not attempt to fetch placeholder URLs.
- Providers used **only** for `manual` or `reserve` roles must keep `health-check.enable: false`.
- Never commit subscription URLs, credentials, controller secrets, personal network exceptions, or rendered `dist/*.yaml` into this **public** repository, and never print secrets/tokens in logs or reports. (Personal device specs may live in a user-owned private config repository—see `deploy/multi-device.md`.)

### 4. Render and validate

- Install `requirements.txt` in a local `.venv` (avoiding PEP 668 conflicts) unless a compatible PyYAML is already available.
- Render only the requested target with `render.py --devices <path> --target <target>`.
- Prepare `BundleMRS.7z` (from `MetaCubeX/meta-rules-dat` releases) in the Mihomo HomeDir or confirm working bootstrap access before stopping an existing proxy.
- Validate the candidate config against the real HomeDir using the **target** binary (`<target-mihomo> -t -d <HomeDir> -f <candidate.yaml>`—official Mihomo cannot validate `type: smart` configs). Use normal `sudo` or desktop Polkit prompts when privileged access is needed—never ask for passwordless `sudo`.
- Avoid running a second Mihomo instance on alternate ports for connectivity tests while an existing TUN is active; alternate ports do not isolate outbound routing or system DNS. Stick to the direct path: render → validate → back up → replace → verify.

### 5. Deploy safely

Follow `deploy/<platform>/README.md` (`linux`, `macos`, `windows`, or `openclash`) and `deploy/core-selection.md`:
- Back up any working config (and working binary when switching cores) before replacing it, and prefer atomic replacement after validation.
- Keep deployed config filename stable (`config.yaml`) so `cache.db` selections and Smart statistics remain intact across updates.
- Reuse existing system services (such as distro `systemd` units and drop-ins) when migrating rather than overwriting them; when using Smart on a distro with package-managed Mihomo, prevent package updates from silently overwriting the Smart binary (see `deploy/core-selection.md`). Restart an already-running service instead of relying on `enable --now`.
- Stop any conflicting TUN or DNS manager before activating a different client, while keeping its installation and configuration intact until the new setup has been verified.
- Establish a rollback path and confirm before switching network-critical services if an active remote session could be interrupted.
- On OpenClash, preserve existing firewall, Dnsmasq, LAN bypass, and DHCP settings, and inspect OpenClash's generated runtime YAML rather than treating the rendered source as final.

### 6. Verify actual operation

`mihomo -t` only checks syntax and is not live verification. Verify as applicable:
- Service is active and survives reload/restart.
- Inspect available node regions after loading providers; adapt `region-filters` and default selections in the private config to match real available regions (do not mislabel unrelated regions as fixed-country egress).
- DNS resolution and normal browsing work.
- Domestic sites and supported CN downloads take `DIRECT`.
- Overseas traffic uses the proxy, and AI services hit their intended egress groups.
- LAN and VPN access still work.
- Zashboard opens (`http://127.0.0.1:9090/ui/` on desktop, or the router's configured OpenClash controller address on gateways) with loaded providers and rulesets.
- If **Smart** is enabled, verify `GET /version` reports the Smart core, check `GET /group/weights` (note empty weights before traffic accumulates are normal), and verify AI UDP/QUIC behavior.
- On macOS, verify TUN DNS registration and clean restoration on stop, network switching, Captive Portal, and sleep/wake before retiring the previous GUI client.
- On Windows, verify service startup, folder ACLs, TUN routing, and reboot persistence.
- On OpenClash, validate against the router's installed Smart binary and runtime config (confirming plugin Smart overrides do not conflict with rendered groups).

Never claim untested behavior has been verified.

### 7. Report concisely

Summarize:
- Installed versions, target deployed, local checkout path, private config path, Mihomo HomeDir, and Git commit SHA(s) for the public template (and private config repo if applicable).
- Service status and active config path.
- Actual Zashboard URL (`http://127.0.0.1:9090/ui/` on desktop, or the router's configured controller URL on gateways) — recommend installing desktop Zashboard as a web app (PWA: Chrome/Edge "Install app" or macOS Safari "Add to Dock").
- Recommend installing the bundled `mihomo` Skill (`skills/mihomo/SKILL.md`) at user scope for ongoing diagnostics and maintenance across projects (`npx skills add Starfie1d1272/mihomo-unified-config --skill mihomo -g`, or via the current agent's native skill installation mechanism without requiring Node.js); offer to install it if the user agrees.
- What was verified vs. what still needs manual checking.
- Commands to stop or roll back.
- **Multi-device reminder**: When shared configuration, private shared settings, or rendering logic changes, remind the user to regenerate and apply the configuration on other affected devices.

Never include subscription URLs, tokens, or secrets in the summary.

### Optional: Multi-device setup

For users managing multiple devices, offer (after initial deployment succeeds) to keep their personal `devices.local.yaml` in a separate private Git repository—or reuse an existing private config repository—following `deploy/multi-device.md`. Do not create or push repositories without explicit user confirmation.

## Repository Maintenance

- Keep MetaCubeX `.mrs` as the primary ruleset source.
- Preserve the 5 gateway / 8 client visible group structure.
- Avoid adding template DSLs, wrapper daemons, or extra dependencies.
- Run `python3 -m unittest discover -s tests` and `mihomo -t` checks after changes.
