# Managing Multiple Devices

When running `mihomo-unified-config` across multiple desktops or OpenClash routers, keep the public templates and your personal settings in two separate repositories:

- **Public upstream (`mihomo-unified-config`)**: shared rules, `.mrs` rulesets, `client.yaml`, `gateway.yaml`, `render.py`, and deployment guides.
- **Private config repo (e.g. `mihomo-private`, or an existing private dotfiles/config repo)**: your `devices.local.yaml` with providers, preferred egress nodes, and per-device network exceptions.

You do **not** need to fork the public repo or copy its templates into your private repo.

## What to Sync vs. Keep Local

| Layer | Sync across devices? | Notes |
| --- | --- | --- |
| Public routing templates (`base.yaml`, etc.) | Yes (`git pull`) | Shared upstream rules and group structure |
| Personal device spec (`devices.local.yaml`) | Yes (private repo) | Subscriptions, default selections, LAN/VPN exceptions |
| Rendered configs (`dist/*.yaml`) | No (render on demand) | Generated locally or pushed to routers from a main machine |
| Runtime state (`cache.db`, Smart DB, live `now` selections, logs) | No (per-device) | Switching a node temporarily on your laptop shouldn't disrupt your router |

## Minimal Private Repo Layout

```text
mihomo-private/
├── README.md
├── .gitignore          # ignore dist/, *.tmp, caches, and decrypted files if using encryption
└── devices.local.yaml  # or devices.enc.yaml if encrypting secrets
```

## Handling Subscription URLs & Secrets

Choose the level that matches your comfort and workflow—no extra tooling is required by `render.py`:

- **Pragmatic default (solo private repo)**: Store `devices.local.yaml` directly in a dedicated, strictly private Git repository protected by 2FA/SSH keys. Subscription URLs can be reset from your provider dashboard if ever exposed, and keeping a single private repo avoids extra tooling friction. Keep `dist/*.yaml` out of git and never make the repository public.
- **Optional hardening (encrypted in Git or password manager)**: If you prefer not committing plaintext tokens or controller secrets to Git history, encrypt the file with [SOPS](https://sops.pages.dev/) + `age` (commit `devices.enc.yaml`, decrypt locally to `devices.local.yaml` before running `render.py`), or inject credentials from your existing password manager.

## Update Workflows

### Desktops (Linux / macOS / Windows)

Pull updates on the device when you want to apply changes (or ask your coding agent to sync your Mihomo config):

```bash
cd ~/GitHub/mihomo-unified-config && git pull
cd ~/GitHub/mihomo-private && git pull
cd ~/GitHub/mihomo-unified-config
.venv/bin/python render.py --devices ../mihomo-private/devices.local.yaml --target linux
```

Validate with `mihomo -t`, copy to your Mihomo HomeDir, and reload or restart the service.

### OpenClash Gateways (Central Render)

Routers do not need Git, Python, SOPS, or an agent. Render `gateway-home` / `gateway-dorm` on your main desktop, upload the generated YAML to OpenClash (via LuCI or SSH), validate with `clash_meta -t`, and apply.

## Resilience Rule

Always keep the last-known-good config locally on each device. Mihomo must be able to start and serve traffic even when GitHub or your private repository is unreachable.
