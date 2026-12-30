# Linux Deployment (Native Mihomo + systemd)

Optional [local route overrides](../routes/README.md) are an explicit staged opt-in; ordinary deployment is unchanged.

Optional [Running History](../running-history.md) uses its own Recorder service. Enable or update it independently; no Mihomo, OpenClash, or firewall changes are needed.

## Requirements

- **Standard core (`core: standard`)**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) binary (`>= v1.19.33`). Distro packages (e.g., Arch/CachyOS) typically install to `/usr/bin/mihomo` with a unit at `/usr/lib/systemd/system/mihomo.service`; manual installs often use `/usr/local/bin/mihomo`.
- **Smart core (`core: smart`)**: [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`.gz`, `.deb`, `.rpm`, or Arch `.pkg.tar.zst` matching your architecture). To keep distro updates from overwriting Smart—and simplify rollback—install to `/usr/local/bin/mihomo-smart` and point a `systemd` drop-in (`systemctl edit mihomo`) at it, or hold the distro `mihomo` package. See [`../core-selection.md`](../core-selection.md).
- Rendered `dist/linux.yaml` from `render.py --devices <private-spec> --target linux`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).
- Normal administrator authentication (`sudo` or your desktop's Polkit prompt) for writing `/etc/mihomo` and managing `systemd`.

## Path A: Migrating an Existing Mihomo systemd Service

1. Inspect the active unit (`systemctl cat mihomo`) to confirm the actual binary path (`ExecStart`), HomeDir (`-d`), and any existing drop-in overrides. Keep the distro unit intact.
2. Back up the live config—and any existing drop-in/binary when switching cores—**before** modifying service definitions or configs. Validate the **candidate** file with the **target** binary (`MIHOMO_BIN=/usr/bin/mihomo` for Standard or `/usr/local/bin/mihomo-smart` for Smart), then install atomically with `0600` permissions:
   - If switching to **Smart** via `/usr/local/bin/mihomo-smart`, add a `systemd` drop-in (`sudo systemctl edit mihomo`) after validation while preserving existing distro unit flags:

     ```ini
     [Service]
     ExecStart=
     ExecStart=/usr/local/bin/mihomo-smart -d /etc/mihomo
     ```

   ```bash
   MIHOMO_BIN=/usr/bin/mihomo  # or /usr/local/bin/mihomo-smart for core: smart
   OWNER_USER="${SUDO_USER:-$USER}"
   sudo cp -a /etc/mihomo/config.yaml /etc/mihomo/config.yaml.bak
   sudo install -m 600 dist/linux.yaml /etc/mihomo/config.yaml.new
   if command -v setfacl >/dev/null 2>&1; then
     sudo setfacl -m "u:${OWNER_USER}:r" /etc/mihomo/config.yaml.new || \
       echo "WARN: setfacl failed; ${OWNER_USER} will need sudo to read /etc/mihomo/config.yaml" >&2
   else
     echo "NOTE: setfacl not installed; keeping root-only 0600 on /etc/mihomo/config.yaml" >&2
   fi
   sudo "$MIHOMO_BIN" -t -d /etc/mihomo -f /etc/mihomo/config.yaml.new && \
     sudo mv -f /etc/mihomo/config.yaml.new /etc/mihomo/config.yaml
   ```

3. Reload systemd if the drop-in changed, then restart the running service (`enable --now` does not reload an active service):

   ```bash
   sudo systemctl daemon-reload
   sudo systemctl restart mihomo
   ```

## Path B: Fresh Install

1. Create `/etc/mihomo`, place `BundleMRS.7z` inside it if needed for offline cold start, and validate with your chosen target binary:

   ```bash
   MIHOMO_BIN=/usr/bin/mihomo  # or /usr/local/bin/mihomo-smart for core: smart
   OWNER_USER="${SUDO_USER:-$USER}"
   sudo install -d -m 755 /etc/mihomo
   sudo install -m 600 dist/linux.yaml /etc/mihomo/config.yaml.new
   if command -v setfacl >/dev/null 2>&1; then
     sudo setfacl -m "u:${OWNER_USER}:r" /etc/mihomo/config.yaml.new || \
       echo "WARN: setfacl failed; ${OWNER_USER} will need sudo to read /etc/mihomo/config.yaml" >&2
   else
     echo "NOTE: setfacl not installed; keeping root-only 0600 on /etc/mihomo/config.yaml" >&2
   fi
   sudo "$MIHOMO_BIN" -t -d /etc/mihomo -f /etc/mihomo/config.yaml.new && \
     sudo mv -f /etc/mihomo/config.yaml.new /etc/mihomo/config.yaml
   ```

2. If your binary is not at `/usr/bin/mihomo`, update `ExecStart` in `deploy/linux/mihomo.service`, then install and start the unit:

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

2. Open Zashboard at [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) and verify your configured visible groups, loaded providers, DNS resolution, domestic direct routing, and enabled service egress. If startup or key checks fail, follow `Uninstall / Rollback` below.

## Headless Server / Relay Notes

`render.py` supports headless Linux servers directly via `kind: client` + `core: standard` + device-level overrides (no separate server template required; see `skills/mihomo/references/proxy-chains.md` for full examples):
- Set `tun: { enable: false }`, `dns: { enhanced-mode: redir-host }` with domestic UDP resolvers, `external-ui: ""`, `external-ui-url: ""`, and explicit loopback ports (`port`, `socks-port`, `external-controller`) plus any inbound `listeners` and hidden `select` groups for pinned single-node exits. Bind proxy listeners to `127.0.0.1` or a private/mesh interface (or place them behind an authenticated TLS reverse proxy)—never expose unauthenticated listeners or Controller directly to the public internet.
- On hosts that cannot reach `raw.githubusercontent.com` / GitHub Releases, pre-seed `rules/<md5(url)>` (verify zstd magic `28 b5 2f fd`) and `providers/<name>.yaml` (guards against startup provider `EOF`), configure a reachable ruleset update path (`proxy:` or mirror), and verify `/providers/rules` (`ruleCount > 0`) plus survival across `systemctl restart mihomo`.

## Update

- **Config template or private settings**: pull updates (`git pull --ff-only`) and re-run `render.py --devices <private-spec> --target linux`. If the effective configuration changed (or runtime state requires a reload), follow the candidate validation, ACL, and atomic replacement steps in Path A above and run `sudo systemctl restart mihomo`; skip replacing and restarting when unchanged.
- **Mihomo binary**: upgrade via your chosen core's channel (package manager or official releases for Standard; `Prerelease-Alpha` for Smart—do not overwrite a Smart setup with an official `release` package), then `sudo systemctl restart mihomo`.

## Service Control

```bash
sudo systemctl start mihomo
sudo systemctl stop mihomo
sudo systemctl restart mihomo
systemctl status mihomo
```

## Uninstall / Rollback

- **Migrated service / core switch**: restore all three aligned pieces—`/etc/mihomo/config.yaml.bak` → `/etc/mihomo/config.yaml`, the previous binary (or remove/revert the Smart `systemd` drop-in and run `sudo systemctl daemon-reload`), then `sudo systemctl restart mihomo`.
- **Fresh install**:

  ```bash
  sudo systemctl disable --now mihomo
  sudo rm -f /etc/systemd/system/mihomo.service
  sudo systemctl daemon-reload
  ```
