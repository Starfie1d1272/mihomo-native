# macOS Deployment (Native Mihomo + launchd)

## Requirements

- **Standard core (default)**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) binary (`>= v1.19.33`) at `/usr/local/bin/mihomo` (matching `ProgramArguments` in `deploy/macos/com.mihomo.daemon.plist`). On Apple Silicon, if installed via Homebrew (`/opt/homebrew/bin/mihomo`), either symlink it to `/usr/local/bin/mihomo` or update `ProgramArguments` in the plist to match.
- **Smart core (optional, `core: smart`)**: [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`darwin-arm64.gz` on Apple Silicon or `darwin-amd64.gz` on Intel). Install to `/usr/local/bin/mihomo` (or `/usr/local/bin/mihomo-smart` and update the plist) so `brew upgrade` does not overwrite it. See [`../core-selection.md`](../core-selection.md).
- Rendered `dist/macos.yaml` from `render.py --devices <private-spec> --target macos`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Install & Validate

1. Create `/Library/Application Support/mihomo` (and place `BundleMRS.7z` inside if needed for offline cold start). If migrating an existing config, back it up first.
2. Copy your candidate config as `config.yaml.new` with `0600` permissions, validate it with your **target** binary (`/usr/local/bin/mihomo` or `/usr/local/bin/mihomo-smart` matching `ProgramArguments` in the plist) **before** replacing the live config, then move it into place:

   ```bash
   MIHOMO_BIN=/usr/local/bin/mihomo  # or /usr/local/bin/mihomo-smart for core: smart
   sudo install -d -m 755 "/Library/Application Support/mihomo"
   sudo install -m 600 dist/macos.yaml "/Library/Application Support/mihomo/config.yaml.new"
   sudo "$MIHOMO_BIN" -t -d "/Library/Application Support/mihomo" -f "/Library/Application Support/mihomo/config.yaml.new" && \
     sudo mv -f "/Library/Application Support/mihomo/config.yaml.new" "/Library/Application Support/mihomo/config.yaml"
   ```

## Start

```bash
sudo install -m 644 deploy/macos/com.mihomo.daemon.plist /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo launchctl kickstart -k system/com.mihomo.daemon
```

## Verify

1. Open Zashboard at [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) and verify all 8 visible groups, loaded providers, and logs (`/var/log/mihomo.stdout.log` / `/var/log/mihomo.stderr.log`).
2. Before retiring any existing GUI client (such as Clash Verge Rev), verify all items in this `dns-mode: native` checklist:
   - **TUN DNS registration**: `scutil --dns` shows Mihomo's TUN DNS registered on the active network service and DNS queries resolve normally.
   - **Clean DNS restoration**: After stopping (`launchctl bootout`), `scutil --dns` cleanly restores the original DHCP/manual DNS servers.
   - **Sleep / wake cycle**: Lid-close sleep and wake recovers TUN routing and DNS automatically without restarting the daemon.
   - **Wi-Fi / interface switch**: Switching Wi-Fi networks or docking/undocking Ethernet preserves connectivity and updates upstream DHCP DNS.
   - **Captive Portal**: Verify hotel/campus login portals open normally on real networks (`fake-ip-filter` only avoids Fake-IP mapping and does not by itself guarantee `DIRECT` routing).

## Update

- **Config template or private settings**: pull updates (`git pull --ff-only`), re-run `render.py --devices <private-spec> --target macos`, follow the candidate validation and replacement steps above, then run `sudo launchctl kickstart -k system/com.mihomo.daemon`.
- **Mihomo binary or core switch**: back up `config.yaml`, the previous binary, and `com.mihomo.daemon.plist`, stage and validate the candidate config with the target binary, replace the binary (from Homebrew/official releases for Standard or `Prerelease-Alpha` for Smart—never overwrite Smart with official `release`), then restart via `kickstart -k` (or `bootout` + `bootstrap` + `kickstart -k` if `com.mihomo.daemon.plist` changed).

## Stop / Restart

```bash
sudo launchctl kickstart -k system/com.mihomo.daemon
sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist
```

## Uninstall / Rollback

- **Core switch rollback**: restore the backed-up `config.yaml`, previous binary, and `com.mihomo.daemon.plist` (`ProgramArguments`), then `sudo launchctl bootout` / `bootstrap` / `kickstart`.
- **Full uninstall**:

  ```bash
  sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist
  sudo rm -f /Library/LaunchDaemons/com.mihomo.daemon.plist
  ```

Confirm `scutil --dns` has restored your normal DNS before re-enabling your previous proxy client.
