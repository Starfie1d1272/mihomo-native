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
- `deploy/{platform}/README.md`: platform installation, verification, update, and rollback commands.
- `skills/mihomo/SKILL.md`: operational skill for diagnostics, Controller APIs, and Smart/TUN maintenance.

Read the relevant files before making changes. Reuse `deploy/{platform}/README.md` instead of inventing separate installation steps.

## Deployment Workflow

### 1. Load repository knowledge & inspect the environment (Preflight)

First locate an existing local checkout by its Git remote rather than directory name (including the former `mihomo-unified-config` checkout; reuse it and update its remote URL to `mihomo-native` if needed). If none exists, clone `https://github.com/Starfie1d1272/mihomo-native.git` to a sensible workspace directory.

For **first-time deployment or migration**, read `skills/mihomo/SKILL.md`, `deploy/core-selection.md`, and `devices.example.yaml` into context before preflight and recommendations (for repo tasks, the in-repo `SKILL.md` takes precedence over any older global copy). For **routine updates or diagnostics**, load only the task-relevant files (typically `skills/mihomo/SKILL.md` plus the private spec or target platform guide).

Also check whether the user already has a private `devices.local.yaml` or private config repo (e.g. `../mihomo-private`) so shared subscriptions and roles can be reused instead of recreated.

Automatically inspect the machine (never ask the user facts you can discover locally):
- OS, CPU architecture, and Python (`>= 3.10`; no need to upgrade to CI's 3.15).
- Installed Mihomo binary path, install channel (distro package, Homebrew, manual), and version (`>= v1.19.33`, standard vs. `alpha-smart`).
- Existing proxy apps (Clash Verge Rev, Mihomo Party, provider clients, OpenClash), system services, and active TUN interfaces.
- Existing private config repos / `devices.local.yaml`, subscription URLs or local node files, custom User-Agent headers, fixed egress nodes, local proxy listeners (e.g. `mixed-port: 7890`), and LAN/VPN/IPv6/DNS exceptions.
- Whether the user is connected remotely (SSH/RDP) over a link that TUN/DNS changes could interrupt.

Reuse existing compatible binaries, packages, and private configs whenever possible.

### 2. Summarize findings & confirm key choices (First-time deployment / migration only)

Skip this step during routine updates, diagnostics, or when the user already stated all preferences.

Present a concise preflight summary (detected setup, reusable items, and grounded recommendations—e.g. keep an existing Smart core instead of downgrading, reuse an existing private repo, keep detected listeners/VPN exceptions, keep `uselightgbm: false` on low-RAM routers), then ask **only unresolved decisions in one compact message**:
1. **Private config source** (only if no local private repo/`devices.local.yaml` was found): ask whether to clone an existing remote private config repo from another device, migrate detected local configs, or start fresh.
2. **Core choice** (skip if already specified): **Standard Mihomo** (`core: standard`, official stable + `url-test`, package-manager friendly) vs. **Mihomo Smart** (`core: smart`, adaptive live-traffic selection + optional `policy-priority`, rolling Alpha).
3. **Migration scope** (skip on fresh installs or if already specified): preserve detected listeners (`mixed-port: 7890`, etc.) and LAN/VPN exceptions vs. clean defaults.
4. **Provider roles** (only when multiple subscriptions or ambiguous roles are detected; skip for single-subscription setups): confirm `automatic` vs. `manual`/`reserve` assignment.
5. **Fixed egress needs** (independent of subscription count; skip if already clear): confirm whether to keep detected fixed egress nodes or country listeners (`固定出口·美国/日本/德国`).

Once answered, proceed directly through render → validate → deploy → verify without asking confirmation on every step (except before interrupting an active SSH/RDP session).

### 3. Prepare private configuration

Support all three starting points:
- **Existing proxy client / private repo**: reuse an existing local or cloned remote `devices.local.yaml` if available; otherwise extract subscription URLs, custom headers, fixed nodes, and LAN/VPN/DDNS exceptions from existing configs.
- **Local node YAML**: reuse Mihomo's native `file` (path relative to HomeDir with a `proxies:` list) or `inline` (`payload:`) provider directly—no converter needed.
- **Fresh setup**: ask for Clash/Mihomo subscription URL(s) only when none can be discovered locally.

Create or update `devices.local.yaml` **outside** this public repo based on `devices.example.yaml`:
- Set `core: smart` or `core: standard` explicitly when overriding the platform default, and keep the installed binary aligned (`render.py` rejects conflicting `region-group-defaults.type` or Smart-only keys under `core: standard`).
- Prefer extracting sensitive fields via a local script/tool rather than printing raw credentials into logs; when checking whether existing subscriptions match a private repo, compare full URLs or digests locally and report only match status (never print credentials or partial hashes into context/logs). Keep private specs, backups, rendered files, and any temporary staging directories restricted (`0600`/`0700` on POSIX), and remove temporary copies containing credentials or provider caches after verification (while keeping the valid rollback backup and `cache.db`).
- When migrating to a fresh HomeDir with a shared private repo, check whether shared `default-selected` differs from the user's previous client business-group selections; restore intended selections via the Controller API rather than copying `cache.db` across devices.
- Single-provider setups can assign the same provider to `automatic` and `manual` (`reserve: []`) and remove unused example providers. Providers used **only** for `manual`/`reserve` must keep `health-check.enable: false`.
- Never commit credentials, secrets, personal exceptions, or `dist/*.yaml` into this **public** repo (see `deploy/multi-device.md` for private config repos).

### 4. Render, bootstrap & validate

- Install `requirements.txt` in `.venv` (avoiding PEP 668 errors) unless a compatible PyYAML is already available.
- Render only the requested target: `render.py --devices {path} --target {target}`.
- Check bootstrap reachability before stopping an existing proxy; reuse valid caches or prepare offline resources only when needed:
  - **All modes**: `BundleMRS.7z` (from `MetaCubeX/meta-rules-dat` releases), optional Zashboard static assets, and initial provider fetch capability/cache. On native Mihomo, HTTP rulesets without an explicit `path` use URL-hashed cache filenames—do not preseed guessed `rules/{name}.mrs` files (OpenClash rewrites rule-provider paths to `./rule_provider/{name}`); missing bundle warnings are non-fatal once rulesets load cleanly.
  - **Smart + `prefer-asn: true`**: `{HomeDir}/ASN.mmdb` (otherwise auto-downloaded on init).
  - **Smart + `uselightgbm: true`**: `{HomeDir}/Model.bin` (otherwise auto-downloaded on init).
- Validate the candidate config against the real HomeDir with the **target** binary (`{target-mihomo} -t -d {HomeDir} -f config.yaml.new`). Verify downloaded binary checksums before execution.
- Do not run a second Mihomo instance on alternate ports while an existing TUN is active; follow render → validate → back up → replace → verify.

### 5. Deploy safely

Follow `deploy/{platform}/README.md` (`linux`, `macos`, `windows`, or `openclash`) and `deploy/core-selection.md`:
- **Execute authorized actions directly**: When capable, execute privileged steps directly via native OS authorization (`sudo`/Polkit, macOS `osascript ... with administrator privileges`, Windows UAC) using restricted staging directories—only ask the user to run commands manually when genuinely blocked by tool limitations. Never ask for admin passwords or passwordless `sudo`.
- Keep binary, config, and service definition aligned: back up all three before switching cores, validate the candidate with the target binary, and follow the platform guide's install/isolation steps (preventing package managers from overwriting Smart).
- Keep the deployed filename stable (`config.yaml`) so `cache.db` selections and Smart statistics persist across updates.
- Reuse existing system services when migrating; restart active services rather than relying on `enable --now`.
- Stop conflicting TUN/DNS managers (and disable legacy client auto-start services/tasks) before activating Mihomo, keeping them installed until live verification passes. Warn the user before a brief network cutover, batch related privileged steps to minimize repeated prompts, and confirm before interrupting an active remote session.
- On OpenClash, preserve firewall/Dnsmasq/LAN bypass/DHCP settings and inspect OpenClash's generated runtime YAML.

### 6. Verify actual operation

`mihomo -t` validates configuration parsing and initializes required local resources (which may download `ASN.mmdb` or `Model.bin`), but does **not** verify live traffic, DNS, TUN routing, or proxy usability. Verify as applicable:
- Service is active and survives reload/restart.
- Adapt `region-filters` and `default-selected` to real available node regions, and on single-region or small subscriptions confirm default business groups (YouTube, TikTok, AI, etc.) resolve to usable nodes—adjust group targets or defaults rather than stuffing mismatched regions into named region groups or mislabeling fixed-country egress.
- DNS resolution, browsing, domestic `DIRECT` (including CN downloads), overseas proxy, AI egress, and LAN/VPN access work.
- Zashboard opens (`http://127.0.0.1:9090/ui/` on desktop, or router controller URL on gateways) with loaded providers and rulesets.
- If **Smart** is enabled: confirm `GET /version` reports Smart, check `GET /group/weights` (empty weights before traffic accumulates do not alone prove failure), and verify AI UDP/QUIC behavior.
- On macOS: verify `dns-mode: native` registration/restoration (`scutil --dns`), Wi-Fi switch, Captive Portal, and sleep/wake before retiring the previous GUI client.
- On Windows: verify service startup, NTFS ACLs, TUN routing, and reboot persistence.
- On OpenClash: validate with the router's actual core binary/HomeDir, inspect generated runtime YAML (confirming plugin Smart overrides and DNS / node-resolver settings do not conflict with rendered groups), and verify via an explicit router proxy port or a non-bypassed LAN client to avoid interference from the management host's own TUN.

Never claim untested behavior has been verified.

### 7. Report concisely

Lead with the actual Zashboard URL and essential user next steps, then provide technical details:
- **Zashboard & next steps**: Actual Zashboard URL (`http://127.0.0.1:9090/ui/` on desktop, or the router's configured controller URL on gateways). On first-time desktop setup, recommend installing it as a web app (PWA: Chrome/Edge "Install app" or macOS Safari "Add to Dock"), enabling **Auto upgrade UI** and **Check core update** while keeping **Auto upgrade core** off (core upgrades should follow the package manager or `deploy/core-selection.md`), avoiding launching any migrated legacy GUI client's TUN/system proxy concurrently, and verifying reboot auto-start.
- **Bundled Skill**: Recommend installing `skills/mihomo/SKILL.md` at user scope for ongoing diagnostics (`npx skills add Starfie1d1272/mihomo-native --skill mihomo -g`, or via the agent's native skill directory without Node.js); offer to install it if agreed. Keep the installed upstream Skill updateable—store machine-specific paths or service names in local agent memory/notes rather than editing the installed upstream copy.
- **Optional local quick control**: Offer to create a lightweight local shortcut (such as `proxy on` / `proxy off` / `proxy restart` / `proxy status`, or `mihomoctl`) tailored to the user's shell and OS service manager for offline recovery—never overwrite existing commands, alter boot auto-start, add passwordless elevation, or introduce a background daemon.
- **Deployment summary**: Installed versions, target deployed, local checkout path, private config path, Mihomo HomeDir, service status, active config path, and Git commit SHA(s) for the public template (and private config repo if applicable).
- **Verification & rollback**: Clearly separate verified checks from items still needing manual/reboot confirmation, and include stop/rollback commands.
- **Multi-device reminder**: When shared configuration, private shared settings, or rendering logic changes, remind the user to regenerate and apply the configuration on other affected devices.

Never include subscription URLs, tokens, or secrets in the summary.

### Optional: Multi-device setup

For users managing multiple devices, offer (after initial deployment succeeds) to keep their personal `devices.local.yaml` in a separate private Git repository—or reuse an existing private config repository—following `deploy/multi-device.md`. Do not create or push repositories without explicit user confirmation.

## Repository Maintenance

- Keep MetaCubeX `.mrs` as the primary ruleset source.
- Preserve the 5 gateway / 8 client visible group structure.
- Avoid adding template DSLs, wrapper daemons, or extra dependencies.
- Run `python3 -m unittest discover -s tests` and `mihomo -t` checks after changes.
