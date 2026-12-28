# AGENTS.md

## Purpose

This repository provides a clean, version-controlled, on-demand Mihomo setup for native Linux, macOS, and Windows desktops, plus OpenWrt native (`procd`) and OpenClash gateways.

When asked to install, configure, migrate, update, or troubleshoot this project, adapt to the user's actual machine, node inventory, and preferences instead of blindly applying a fixed template or interrogating the user item-by-item.

## Canonical Files

- `README.md` (Simplified Chinese primary) / `README.en.md` (English): user-facing overview and quick start.
- `POLICY.md`: routing architecture, on-demand group contracts, probe boundaries, and operational principles.
- `devices.example.yaml`: annotated device & provider schema (single-airport, pure-manual/VPS, power-user, and `dialer-proxy` examples).
- `base.yaml`: shared `.mrs` rulesets, baseline rules, and region filters.
- `client.yaml`: shared desktop baseline (MIPS TUN, Fake-IP DNS, Zashboard).
- `gateway.yaml`: shared OpenClash gateway baseline (Smart region groups).
- `gateway-native.yaml`: shared native OpenWrt (`procd` + `fw4`) gateway baseline (Smart region groups, loopback-only API by default).
- `render.py`: deterministic YAML generator (on-demand `regions`, `services`, `fixed-egress`, `extra-proxy-groups`, and per-device `core: standard | smart`).
- `deploy/core-selection.md`: Standard vs. Smart core comparison, install sources, upgrade safety, and switching guide.
- `deploy/{platform}/README.md`: platform installation, verification, update, and rollback commands.
- `skills/mihomo/SKILL.md`: operational skill for generic Mihomo clients and `mihomo-native` diagnostics/maintenance.

Read the relevant files before making changes. Reuse `deploy/{platform}/README.md` instead of inventing separate installation steps.

## Deployment Workflow

### 1. Load repository knowledge & inspect the environment (Preflight)

Locate an existing local checkout by its Git remote rather than directory name and reuse it if found; otherwise clone `https://github.com/Starfie1d1272/mihomo-native.git` to a sensible workspace directory.

Load supporting docs **progressively as the task requires** rather than upfront before preflight: read `skills/mihomo/SKILL.md` when inspecting/migrating an existing proxy or verifying live operation (for repo tasks, the in-repo copy takes precedence over any older global copy), `deploy/core-selection.md` when recommending, installing, or switching cores, `devices.example.yaml` when writing `devices.local.yaml`, `deploy/{platform}/README.md` once the target platform is known, and `POLICY.md` or `deploy/multi-device.md` only when architecture details or multi-device sync apply.

Automatically inspect the machine (never ask the user facts you can discover locally):
- OS, CPU architecture, and Python (`>= 3.10`; no need to upgrade to CI's 3.15).
- Installed Mihomo binary path, install channel (distro package, Homebrew, manual), and version (`>= v1.19.33`, standard vs. `alpha-smart`).
- Existing proxy apps (Clash Verge Rev, Clash Party / Mihomo Party, FlClash, OpenClash), system services, and active TUN interfaces. On **Windows**, cross-check the running process / Controller API against possible MSIX AppData redirection (`Packages\<PFN>\LocalCache\Roaming`) so you inspect the real active data directory.
- Existing private config repos / `devices.local.yaml`, local proxy listeners (e.g. `mixed-port: 7890`), custom User-Agent headers, and LAN/VPN/IPv6/DNS exceptions. When migrating from a legacy GUI client, enumerate **all saved subscription profiles (including inactive ones)**, local static node files, and custom overrides/merge scripts—not just the currently active runtime config or Controller API—without fetching or probing inactive subscriptions unnecessarily.
- **Lightweight redacted inventory scan**: reuse existing local provider caches (`providers/*.yaml`) or active Controller `GET /providers/proxies` metadata first—**never actively probe all nodes and never print credentials or raw node URLs**. Note only coarse facts: provider count, detected regions (`hk`/`tw`/`jp`/`sg`/`kr`/`us`/`de`/`uk`), flat-rate vs. metered/manual traits, self-hosted static/landing nodes, or multi-tier nodes inside one subscription.
- Whether the user is connected remotely (SSH/RDP) over a link that TUN/DNS changes could interrupt.

Reuse existing compatible binaries, packages, and private configs whenever possible.

### 2. Recommendation-first plan (First-time deployment / migration only)

Skip this step during routine updates, diagnostics, or when the user already stated their preferences. If an existing `devices.local.yaml` already defines the user's personal baseline (`providers`, `roles`, `core`, `regions`, `services`, `fixed-egress`, `extra-rules`, `extra-fake-ip-filter`), inherit it directly for the new device and only confirm OS/LAN-specific differences instead of re-interviewing from scratch.

**Separate technical execution from product choices**: handle technical details autonomously (Python/venv, binary checksums, regex/YAML syntax, service setup, rollback), and confirm **product choices** (Standard vs. Smart core, which discovered subscriptions to keep and their billing/usage roles, service/region/fixed-egress setup, and retiring the legacy client) in **one compact recommendation-first pass** with sensible defaults pre-marked—using the harness's native interactive selection UI when available, or one concise message the user can accept directly. Never turn into a multi-turn questionnaire bot.

Recommend capabilities **only when they fit the user's detected inventory or stated goals**:
- **Core selection (`deploy/core-selection.md`)**: recommend **Smart** (`core: smart`) when the actual automatic candidate pool has `> 5` nodes overall or `> 3` within a region (or multi-provider/throughput variance); recommend **Standard** (`core: standard`) for small/manual-only pools or users preferring official stable releases / package-manager updates. Preserve an already-running compatible core on routine updates, and write `core:` explicitly in newly generated `devices.local.yaml`.
- **Minimal vs. on-demand groups**: single-airport users work cleanly with 1 visible group (`国外流量`) plus `regions` matching actual inventory. AI services may have different regional availability from ordinary browsing—recommend independent service routing (`services: { ai: true }` for general AI users, noting that merged `ai: true` leaves Google/Gemini on `国外流量` unless `google: true` or `google: { target: AI }` is added, or split `claude`/`openai`/`google`/`ai-general`/`youtube`/`tiktok` for heavy multi-service use) when this matters; a separate group alone provides independent egress selection and does not by itself guarantee region eligibility or stable exits. Recommend `auto-fallback` only when `automatic` has multiple suitable nodes (skip on single-node setups; use explicit `filter` or `filter: false` when node names do not match region regexes).
- **Provider roles & pure-manual setups**: for ordinary single-airport users, put the provider in **both** `roles.automatic` and `roles.manual` so `国外流量` gets automatic selection (`全网优选`) while still allowing direct manual node picking. In multi-provider setups, assign flat-rate pools to `roles.automatic` and metered/dedicated lines to `roles.manual` (`health-check.enable: false`). For pure-manual or single self-hosted VPS setups, set `roles.automatic: []` (zero hidden auto groups, zero background probes).
- **Single-provider multi-tier probe isolation**: if a single subscription mixes flat-rate nodes with high-multiplier/metered nodes, recommend splitting it into two logical providers with complementary `filter`/`exclude-filter` so only the flat-rate slice enters `roles.automatic`.
- **Running History**: In the same short plan as the dashboard, recommend [Zashboard Recorder](deploy/running-history.md) when the user values change history or troubleshooting. Treat dashboard and recorder as separate choices, including headless recorder-only use. Prefer an already-authorized recorder; add or update it independently of Mihomo and only after host deployment authorization. Do not restart or reconfigure the core for Recorder alone.
- **Optional power features**: offer `fixed-egress` loopback listeners only if the user needs pinned local ports (e.g. CLI/automation/fingerprint browsers), native `dialer-proxy` chains only if static landing/residential nodes are present, and `enable-ads-rule: true` only on request.
- **Optional deep node/IP quality evaluation**: default to fast setup from the lightweight inventory scan. Only when measured node/IP quality could materially change routing choices (such as AI-sensitive workflows, multiple or unfamiliar providers, or pinned fixed exits—not ordinary single-provider browsing, routine updates, or inheriting an already-verified baseline), include an opt-in deep evaluation choice inside the same confirmation pass, briefly stating its benefit, estimated extra time based on candidate node count, and minor traffic cost (if the user already requested a full audit, state scope/time/cost without re-asking). If a verified isolated exit already exists, you may probe first; otherwise deploy the base setup with an optional reusable diagnostic exit (see `skills/mihomo/references/assessment.md`), verify live operation, then probe and refine selections.

Once product choices and any genuine blockers are resolved, proceed directly through render -> validate -> deploy -> verify without asking permission at every step (except before interrupting an active SSH/RDP session).

### 3. Prepare private configuration

- **Migration asset boundary**: when migrating from a legacy GUI client, extract only **business assets** (subscription URLs, custom headers, static nodes, LAN/VPN/DDNS/proxy-port exceptions, and desired group selections). Never copy GUI internal state directories (`verge.yaml`, `profiles.yaml`, `cache.db`, GUI service units).
- **Local static nodes & chains**: reuse Mihomo's native `type: file` (relative to HomeDir with `proxies:`) or `type: inline` (`payload:`) providers, and native `dialer-proxy` for landing chains—no external converter or custom DSL needed.
- Create or update `devices.local.yaml` **outside** this public repo based on `devices.example.yaml`:
  - Keep `core: standard | smart` aligned with the installed binary (`render.py` rejects conflicting `region-group-defaults.type` or Smart-only keys under `core: standard`).
  - Extract sensitive fields via a local script rather than printing raw credentials into context/logs; compare full URLs/digests locally and report only match status. Keep private specs, backups, rendered files, and temporary staging dirs restricted (`0600`/`0700` on POSIX). Keep only the rollback artifact needed for recovery (normally one last-known-good `config.yaml.bak` per device—do not accumulate timestamped backups), and remove task-created temporary files, helper scripts, and superseded backups after verification while preserving `cache.db` and user-managed backups.
  - Providers used **only** for `manual`/`reserve` must keep `health-check.enable: false`.
  - Never commit credentials, secrets, personal exceptions, or `dist/*.yaml` into this **public** repo (see `deploy/multi-device.md` for private config repos).

### 4. Render, bootstrap & validate

- Install `requirements.txt` in `.venv` (avoiding PEP 668 errors) unless a compatible PyYAML is already available.
- Render only the requested target: `render.py --devices {path} --target {target}`. Always deploy the newly rendered file from the user's private spec—never reuse a pre-existing `dist/*.yaml` (which may come from `devices.example.yaml`).
- When updating an existing deployment, use the active deployed `config.yaml` and private spec as the baseline, comparing structural differences (groups, listeners, DNS) before replacing so existing behavior is preserved unless a change is requested; if the rendered effective configuration is unchanged and no binary, service definition, or runtime issue requires action, skip replacing and restarting.
- Check bootstrap reachability (DoH 443, GitHub/mirrors, and direct TCP to 2–3 provider node entries) before stopping an existing proxy; reuse valid caches or prepare offline resources only when needed (`BundleMRS.7z`, optional Zashboard static assets, `ASN.mmdb` for Smart + `prefer-asn: true`, `Model.bin` for Smart + `uselightgbm: true`). HTTP rulesets without `path` cache at `rules/<md5(url)>` (no extension, zstd magic `28 b5 2f fd`—verify magic/size when pulling via mirrors so CDN error text does not silently load as empty), and on restricted networks pre-seed `providers/*.yaml` as well to guard against cold-start provider `EOF`.
- Validate the candidate config against the real HomeDir with the **target** binary (`{target-mihomo} -t -d {HomeDir} -f config.yaml.new`). Verify downloaded binary checksums before execution, and edit YAML via a parser (`yaml.safe_load`/`safe_dump`) rather than multiline regexes.
- Never run a second Mihomo instance on alternate ports while an existing TUN is active; follow render -> validate -> back up -> replace -> verify (for headless or TUN-free isolated checks, run unprivileged with a temp HomeDir and random ports).

### 5. Deploy safely

Follow `deploy/{platform}/README.md` (`linux`, `macos`, `windows`, `openwrt`, or `openclash`) and `deploy/core-selection.md`:
- **Execute authorized actions directly**: execute privileged steps via native OS authorization (`sudo`/Polkit, macOS `osascript ... with administrator privileges`, Windows UAC) using restricted staging dirs—only ask the user to run commands manually when genuinely blocked. Never ask for admin passwords or passwordless `sudo`.
- **Desktop config permission model**: on desktop deployments (`macos`, `linux`, `windows`), keep deployed `config.yaml` write-owned by `root`/`SYSTEM` while granting a read-only ACL to the specific device owner on `config.yaml.new` before atomic replacement (per `deploy/{platform}/README.md`; note that Linux POSIX ACLs may display `0640+` due to the ACL mask, so verify effective readability by the owner rather than relying on raw mode bits) so unprivileged local diagnostics (`snapshot.py` / `probe.py`) work without `0644` or elevating agents. Leave OpenClash router permissions unchanged.
- Keep binary, config, and service definition aligned; back up all three before switching cores; keep the deployed filename stable (`config.yaml`) so `cache.db` persists.
- **Verify before tearing down & avoid self-sabotage**: stop conflicting TUN/DNS managers (and disable legacy client auto-start services/tasks) before activating Mihomo, while keeping legacy proxies installed and recoverable (`disable` only, never delete) until live verification passes. Batch privileged steps into a single atomic script (`backup -> -t -> atomic replace -> restart -> live gate -> auto-rollback on failure`) and run read-only diagnostics unprivileged. Never use broad `pkill -f` / `killall` patterns that can terminate the agent's own shell or SSH session—stop processes by exact PID, `launchctl`, or `systemctl`. Warn before a brief network cutover and confirm before interrupting an active remote session.
- On OpenClash, preserve firewall/Dnsmasq/LAN bypass/DHCP settings and inspect OpenClash's generated runtime YAML.

### 6. Verify actual operation

`mihomo -t` validates config parsing only—it does **not** catch empty rulesets, cold-start provider `EOF`, broken DNS/TUN routing, or unreachable proxies. Verify as applicable:
- Service is active, config changes are persisted on disk (not only memory hot-loaded via `PUT /configs`), and the service survives a reload/restart.
- `/providers/proxies` loads expected nodes, `/providers/rules` reports `ruleCount > 0` for every ruleset, and enabled `regions`, `services`, and `default-selected` resolve to usable nodes.
- DNS resolution, domestic `DIRECT` (including CN downloads), overseas proxy, enabled service egress, any enabled `fixed-egress` listeners (per `skills/mihomo/SKILL.md`), and LAN/VPN access work.
- Zashboard opens (`http://127.0.0.1:9090/ui/` on desktop, or router controller URL on gateways) with loaded providers and rulesets.
- If **Smart** is enabled: confirm `GET /version` reports Smart, check `GET /group/weights`, and verify AI UDP/QUIC behavior.
- Platform-specific checks: macOS `dns-mode: native` (`scutil --dns`, Wi-Fi switch, Captive Portal, sleep/wake); Windows service startup, NTFS ACLs, TUN routing, and reboot persistence; OpenClash generated runtime YAML and non-bypassed LAN client or explicit proxy port (`-x http://<router>:7890`).

Never claim untested behavior has been verified.

### 7. Report concisely & deliver offline recovery

Structure the handoff in **two layers**. Assume the user has **no proxy or engineering background** unless they signal otherwise: keep the user-facing layer in plain everyday language without leaking jargon (`PWA`, `TUN`, `Provider`, `ACL`, etc.), and describe only capabilities actually enabled for this device.

1. **User-facing handoff (plain language first)**:
   - **Ready status, always-on model & dashboard**: Confirm the proxy is running in the background and **configured** to start at boot (distinguishing configured auto-start from a reboot-verified check), and give the actual Zashboard URL (`http://127.0.0.1:9090/ui/` on desktop, or router controller URL). Explain clearly that domestic sites connect directly by rules, proxied sites route automatically, and closing the dashboard or AI does not stop the proxy—so they do not need to toggle it manually day-to-day.
   - **How to use their actual groups**: Briefly explain only the visible groups actually generated (click a group to expand and pick a node, keep the top mode on **Rule**, and mention any enabled per-app fixed-port exits in plain terms).
   - **Recommended dashboard setup (first-time desktop)**: Give concrete steps for installing the dashboard as a desktop app in their actual browser, enabling **概览分离** (separated Overview), **Auto upgrade UI**, and **Check core update** while keeping **Auto upgrade core** off, not launching the migrated legacy client concurrently, and confirming auto-start on the next normal reboot.
   - **Offline recovery entry**: By default on first-time desktop deployment (unless the user declines or an equivalent already exists), deliver a verified, short, memorable local control entry wrapping the OS service manager (zero background daemon, no passwordless elevation, no boot-policy changes)—such as a short command like `proxy on` / `off` / `restart` / `status` (avoiding long script paths and renaming if it conflicts) or a clickable desktop shortcut for non-technical users—so they can pause, restart, or recover even when offline.
   - **Agent follow-up & Skill**: Recommend installing `skills/mihomo/` at user scope (`npx skills add Starfie1d1272/mihomo-native --skill mihomo -g`, or by copying the entire `skills/mihomo/` directory—including `scripts/` and `references/`—into the agent's global skills directory without Node.js; store machine-specific paths/service names in local agent memory rather than editing the upstream skill). Give **2–4 personalized natural-language examples** tailored to their actual setup (for users with AI routing, multiple providers, or fixed exits who skipped initial deep probing, naturally include an on-demand node/IP quality check as one example), and close with a simple cue that they don't need to study the config—just ask the agent directly whenever they want to switch nodes, adjust routing, or troubleshoot (or open a redacted GitHub Issue if an unresolved bug remains).
2. **Technical details & troubleshooting record (separate / collapsible block)**:
   - Installed versions, target deployed, local checkout / private config / Mihomo HomeDir paths, deployed structure, notable issues encountered and how they were resolved, verified vs. pending checks, update and rollback commands, and Git commit SHA(s). Keep it concise and structured for future agent handoff or redacted bug reports (`https://github.com/Starfie1d1272/mihomo-native/issues`)—not a raw command transcript. Never include subscription URLs, tokens, or secrets.
3. **Multi-device setup**: Only when the user has multiple devices to sync or already manages configs with Git, offer to track `devices.local.yaml` in a private Git repository following `deploy/multi-device.md` (never create or push repositories without explicit confirmation). When shared routing or provider settings change on a multi-device setup, remind the user to update their other devices too.

## Repository Maintenance

- Keep MetaCubeX `.mrs` as the primary ruleset source.
- Keep public templates neutral and on-demand (zero hardcoded personal preferences; preserve `manual`/`reserve` zero-probe isolation).
- Avoid adding template DSLs, wrapper daemons, or extra dependencies.
- Run `python3 -m unittest discover -s tests -v` (and `mihomo -t` when relevant) after changes to templates, `render.py`, or config contracts; pure documentation edits do not require running the test suite.
