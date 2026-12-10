# Linux Deployment (Native Mihomo + systemd)

## Requirements

- Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) binary (`>= v1.19.33`) installed at `/usr/bin/mihomo` (for example via your distro package manager or GitHub Releases). If installed elsewhere (such as `/usr/local/bin/mihomo`), update `ExecStart` in `deploy/linux/mihomo.service` to match.
- Rendered `dist/linux.yaml` from `render.py --target linux`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Install / Migrate

1. Create `/etc/mihomo` and copy your rendered config with `0600` permissions (back up any existing `/etc/mihomo/config.yaml` first):

   ```bash
   sudo install -d -m 755 /etc/mihomo
   sudo install -m 600 dist/linux.yaml /etc/mihomo/config.yaml
   ```

2. For offline cold start, place `BundleMRS.7z` inside `/etc/mihomo` (the `-d` HomeDir). Subscription providers still need initial fetch capability or an existing cache.

## Validate

Always validate against the real HomeDir **before** starting or reloading:

```bash
sudo /usr/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml
```

## Start

```bash
sudo install -m 644 deploy/linux/mihomo.service /etc/systemd/system/mihomo.service
sudo systemctl daemon-reload
sudo systemctl enable --now mihomo
```

## Verify

1. Check service status and logs:

   ```bash
   sudo systemctl status mihomo
   sudo journalctl -u mihomo -n 50 --no-pager
   ```

2. Open Zashboard at [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) and verify all 8 visible groups, loaded providers, DNS resolution, domestic direct routing, and AI egress.

## Update

- **Config template updates**: pull the repo, re-run `render.py --target linux`, copy to `/etc/mihomo/config.yaml`, run `mihomo -t`, then restart (`sudo systemctl restart mihomo`).
- **Mihomo binary updates**: upgrade via your package manager or replace `/usr/bin/mihomo`, then `sudo systemctl restart mihomo`.

## Stop / Restart

```bash
sudo systemctl restart mihomo
sudo systemctl stop mihomo
```

## Uninstall / Rollback

```bash
sudo systemctl disable --now mihomo
sudo rm -f /etc/systemd/system/mihomo.service
sudo systemctl daemon-reload
```

Restore your previous proxy client or backed-up config as needed.
