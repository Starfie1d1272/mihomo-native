# Managing Multiple Devices

When running `mihomo-native` across multiple desktops or OpenClash routers, keep the public templates and your personal settings in two separate repositories:

- **Public upstream (`mihomo-native`)**: shared rules, `.mrs` rulesets, `client.yaml`, `gateway.yaml`, `render.py`, and deployment guides.
- **Private config repo (e.g. `mihomo-private`, or an existing private dotfiles/config repo)**: your `devices.local.yaml` with providers, preferred egress nodes, and per-device network exceptions.

You do **not** need to fork the public repo or copy its templates into your private repo.

## What to Sync vs. Keep Local

| Layer | Sync across devices? | Notes |
| --- | --- | --- |
| Public routing templates (`base.yaml`, etc.) | Yes (`git pull --ff-only`) | Shared upstream rules and group structure |
| Personal device spec (`devices.local.yaml`) | Yes (private repo) | Subscriptions, default selections, LAN/VPN exceptions (plus any `type: file` static node source YAML you maintain) |
| Rendered configs (`dist/*.yaml`) | No (render on demand) | Generated locally or pushed to routers from a main machine |
| Runtime state (`cache.db`, Smart DB, live `now` selections, logs) | No (per-device) | Switching a node temporarily on your laptop shouldn't disrupt your router |

## Minimal Private Repo Layout

Do **not** copy the public repo's `.gitignore` verbatim—it ignores `*.local.yaml`. Use a minimal `.gitignore` in your private repo instead:

```text
mihomo-private/
├── README.md
├── .gitignore
└── devices.local.yaml  # or devices.enc.yaml if encrypting secrets
```

Example `.gitignore` for `mihomo-private`:

```gitignore
dist/
*.tmp
*.bak
cache.db
ruleset/
ui/
logs/
.DS_Store
# If using SOPS/age encryption, also ignore decrypted output:
# devices.local.yaml
```

## Handling Subscription URLs & Secrets

Choose the level that matches your workflow—`render.py` requires no extra tooling:

- **Personal private repo (recommended starting point)**: Store `devices.local.yaml` in a strictly private Git repository protected by 2FA and SSH keys for simple cross-device management and version rollback. Subscription URLs are access credentials—keep the repository private and never commit rendered `dist/*.yaml`.
- **Optional hardening (encrypted in Git or password manager)**: If you prefer keeping plaintext tokens and controller secrets out of Git history, encrypt the file with [SOPS](https://sops.pages.dev/) + `age` (commit `devices.enc.yaml` and decrypt locally before running `render.py`), or inject credentials from your existing password manager.

## `store-selected` vs. `default-selected` Behavior

Because `base.yaml` enables `profile.store-selected: true`, Mihomo restores each device's cached group selection on reload—meaning an existing valid selection in local `cache.db` can override an updated `default-selected` value from your private repo.

- **Temporary switch on one device**: change via Zashboard or Controller API without editing the private repo.
- **Change default for clean/new devices**: update `default-selected` in `devices.local.yaml`.
- **Apply a new node onto existing devices**: update and reload the config, then check the Controller (or Zashboard) and switch that group if cached `store-selected` kept the previous node—do **not** sync or wipe `cache.db`.

## Update Workflows

### Desktops (Linux / macOS / Windows)

Pull updates on the device when you want to apply changes (or ask your coding agent to sync your Mihomo config):

```bash
cd ~/GitHub/mihomo-native && git pull --ff-only
cd ~/GitHub/mihomo-private && git pull --ff-only
cd ~/GitHub/mihomo-native
.venv/bin/python render.py --devices ../mihomo-private/devices.local.yaml --target linux
```

Validate with `mihomo -t`, copy to your Mihomo HomeDir, and reload or restart the service. Note that Git does not preserve `0600` file permissions—run `chmod 600 devices.local.yaml` after cloning your private repo on a new machine.

### OpenClash Gateways (Central Render)

Routers do not need Git, Python, SOPS, or an agent. Render `gateway-home` / `gateway-dorm` on your main desktop, upload the generated YAML to OpenClash (via LuCI or SSH), validate with `clash_meta -t`, and apply.

## Upgrading Pre-Productization Private Configs

Earlier `devices.local.yaml` files assumed built-in regions, split AI groups, and desktop fixed-egress ports were always generated. Because `render.py` now renders those on demand, add them explicitly to your private `devices.local.yaml` before pulling and re-rendering if you want to keep your previous layout:

```yaml
regions: [hk, jp, sg, us]
services:
  claude: { filter: claude }
  google: { auto-fallback: { filter: jp }, filter: google }
  openai: { auto-fallback: { filter: jp }, filter: openai }
  ai-general: { filter: ai-general }
  youtube: { target: 香港优选 }
  tiktok: { target: 日本优选 }
fixed-egress:
  - { name: 固定出口·美国, port: 20001, listener-name: fixed-us-20001, filter: us }
  - { name: 固定出口·日本, port: 20081, listener-name: fixed-jp-20081, filter: jp }
  - { name: 固定出口·德国, port: 20049, listener-name: fixed-de-20049, filter: de }
```

Set `fixed-egress: []` (and `enable-ads-rule: true` if desired) under gateway devices to match the original router layout.

## Resilience Rule

Always keep the last-known-good config locally on each device. Mihomo must be able to start and serve traffic even when GitHub or your private repository is unreachable.
