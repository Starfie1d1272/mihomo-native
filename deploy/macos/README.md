# macOS Deployment (Native Mihomo + launchd)

## Requirements

- Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) binary (`>= v1.19.33`) at `/usr/local/bin/mihomo` (matching `ProgramArguments` in `deploy/macos/com.mihomo.daemon.plist`). On Apple Silicon, if installed via Homebrew (`/opt/homebrew/bin/mihomo`), either symlink it to `/usr/local/bin/mihomo` or update `ProgramArguments` in the plist to match.
- Rendered `dist/macos.yaml` from `render.py --target macos`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Install / Migrate

1. Create `/Library/Application Support/mihomo` and copy your rendered config with `0600` permissions (back up any existing config first):

   ```bash
   sudo install -d -m 755 "/Library/Application Support/mihomo"
   sudo install -m 600 dist/macos.yaml "/Library/Application Support/mihomo/config.yaml"
   ```

2. For offline cold start, place `BundleMRS.7z` inside `/Library/Application Support/mihomo` (the `-d` HomeDir). Subscription providers still need initial fetch capability or an existing cache.

## Validate

Always validate against the real HomeDir **before** loading the LaunchDaemon:

```bash
sudo /usr/local/bin/mihomo -t -d "/Library/Application Support/mihomo" -f "/Library/Application Support/mihomo/config.yaml"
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

- **Config template updates**: pull the repo, re-run `render.py --target macos`, copy to `/Library/Application Support/mihomo/config.yaml`, run `mihomo -t`, then restart via `kickstart`.
- **Mihomo binary updates**: upgrade via Homebrew or replace `/usr/local/bin/mihomo`, then restart via `kickstart`.

## Stop / Restart

```bash
sudo launchctl kickstart -k system/com.mihomo.daemon
sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist
```

## Uninstall / Rollback

```bash
sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo rm -f /Library/LaunchDaemons/com.mihomo.daemon.plist
```

Confirm `scutil --dns` has restored your normal DNS before re-enabling your previous proxy client.
