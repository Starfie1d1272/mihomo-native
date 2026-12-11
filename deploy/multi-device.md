# Managing Multiple Devices

When running `mihomo-native` across multiple desktops or OpenClash routers, keep the public templates and your personal settings in two separate repositories:

- **Public upstream (`mihomo-native`)**: shared rules, `.mrs` rulesets, `client.yaml`, `gateway.yaml`, `render.py`, and deployment guides.
- **Private config repo (e.g. `mihomo-private`, or an existing private dotfiles/config repo)**: your `devices.local.yaml` with providers, preferred egress nodes, and per-device network exceptions.

You do **not** need to fork the public repo or copy its templates into your private repo.

## What to Sync vs. Keep Local

| Layer | Sync across devices? | Notes |
| --- | --- | --- |
| Public routing templates (`base.yaml`, etc.) | Yes (`git pull --ff-only`) | Shared upstream rules and group structure |
| Personal device spec (`devices.local.yaml`) | Yes (private repo) | Keep shared personal baseline (`providers`, `roles`, `core`, `regions`, `services`, `fixed-egress`, `extra-fake-ip-filter`, `extra-rules`, `default-selected`) at top level so each device block records only OS/LAN-specific overrides (plus any `type: file` static node source YAML you maintain) |
| Rendered configs (`dist/*.yaml`) | No (render on demand) | Generated locally or pushed to routers from a main machine |
| Runtime state (`cache.db`, Smart DB, live `now` selections, logs) | No (per-device) | Switching a node temporarily on your laptop shouldn't disrupt your router |

When onboarding a new machine, treat your existing top-level `devices.local.yaml` (and private repo notes) as the default personal baseline—only add the minimal per-device OS/LAN block instead of duplicating shared routing rules.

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

Follow the corresponding platform deployment guide (`deploy/{platform}/README.md`) to validate with `mihomo -t`, preserve the owner read-only ACL during atomic replacement, and reload or restart only when the effective configuration or runtime state requires it. Note that Git does not preserve `0600` file permissions—run `chmod 600 devices.local.yaml` after cloning your private repo on a new machine.

### OpenClash Gateways (Central Render)

Routers do not need Git, Python, SOPS, or an agent. Render `gateway-home` / `gateway-dorm` on your main desktop, upload the generated YAML to OpenClash (via LuCI or SSH), validate with `clash_meta -t`, and apply.

## Resilience Rule

Always keep the last-known-good config locally on each device. Mihomo must be able to start and serve traffic even when GitHub or your private repository is unreachable.
