# macOS Deployment (Native Mihomo + launchd)

Optional [local route overrides](../routes/README.md) are an explicit staged opt-in; ordinary deployment is unchanged.

Optional [Running History](../running-history.md) uses its own Recorder service. Enable or update it independently; no Mihomo, OpenClash, or firewall changes are needed.

## Requirements

- **Standard core (`core: standard`)**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) binary (`>= v1.19.33`) at `/usr/local/bin/mihomo` (matching `ProgramArguments` in `deploy/macos/com.mihomo.daemon.plist`). On Apple Silicon, if installed via Homebrew (`/opt/homebrew/bin/mihomo`), either symlink it to `/usr/local/bin/mihomo` or update `ProgramArguments` in the plist to match.
- **Smart core (`core: smart`)**: [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`mihomo-darwin-arm64-alpha-smart-{sha}.gz` on Apple Silicon or `mihomo-darwin-amd64-alpha-smart-{sha}.gz` on Intel; match actual release assets and verify SHA256 before running). Keep standalone Smart binaries separated from Homebrew-managed paths (`/opt/homebrew` on Apple Silicon, `/usr/local` on Intel)—for example `/usr/local/bin/mihomo-smart` with `ProgramArguments` updated in the plist. See [`../core-selection.md`](../core-selection.md).
- Rendered `dist/macos.yaml` from `render.py --devices <private-spec> --target macos`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Install & Validate

1. Create `/Library/Application Support/mihomo` (and place `BundleMRS.7z` inside if needed for offline cold start). If migrating an existing config, back it up first.
2. Copy your candidate config as `config.yaml.new` with `0600` `root:wheel` permissions plus a read-only ACL for the device owner (so local unprivileged diagnostics can inspect active `listeners` without `0644` or `sudo`), validate it with your **target** binary (`/usr/local/bin/mihomo` or `/usr/local/bin/mihomo-smart` matching `ProgramArguments` in the plist) **before** replacing the live config, then move it into place atomically:

   ```bash
   MIHOMO_BIN=/usr/local/bin/mihomo  # or /usr/local/bin/mihomo-smart for core: smart
   OWNER_USER="${SUDO_USER:-$USER}"
   sudo install -d -m 755 "/Library/Application Support/mihomo"
   sudo install -m 600 dist/macos.yaml "/Library/Application Support/mihomo/config.yaml.new"
   sudo chmod +a "user:${OWNER_USER} allow read" "/Library/Application Support/mihomo/config.yaml.new"
   sudo "$MIHOMO_BIN" -t -d "/Library/Application Support/mihomo" -f "/Library/Application Support/mihomo/config.yaml.new" && \
     sudo mv -f "/Library/Application Support/mihomo/config.yaml.new" "/Library/Application Support/mihomo/config.yaml"
   ```

## Start

```bash
sudo install -m 644 deploy/macos/com.mihomo.daemon.plist /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo launchctl kickstart -k system/com.mihomo.daemon
```

## macOS Operational Notes

- **Config ownership & read-only ACL**: Keep `/Library/Application Support/mihomo/config.yaml` owned by `root:wheel` (`0600`) for write protection while granting the device owner a read-only ACL (`chmod +a "user:${OWNER_USER} allow read"` on `config.yaml.new` before atomic `mv -f`) so unprivileged diagnostic scripts (`snapshot.py` / `probe.py`) can verify active listeners without opening `0644` or using passwordless `sudo`.
- **Non-TTY elevation**: Coding agents without an interactive TTY can request macOS native administrator authorization via `osascript -e 'do shell script "..." with administrator privileges'` (stage scripts in a restricted directory; never modify `sudoers` or ask for the user's password). Batch root steps into one script with a post-restart health gate and automatic rollback on failure to avoid repeated password prompts or leaving the machine offline, and run read-only diagnostics/isolated checks unprivileged (inspect provider state via the Controller API rather than opening `providers/` permissions).
- **Root vs. user GUI context**: Do not launch user GUI apps as root. When an elevated workflow must interact with a user-session app (such as quitting Clash Verge cleanly), dispatch in the user's session via `launchctl asuser <uid> sudo -u <user> ...`.
- **Inspecting legacy clients**: Check live runtime config and Controller API state (not only raw profile YAML); elevate on demand when reading protected runtime directories.
- **Native DNS & residual proxies**: Verify Native DNS registration and post-stop restoration with `scutil --dns` (e.g. `198.18.0.2` under default config, returning to original DHCP/manual resolvers after stop) paired with real resolution and HTTP checks. Use `scutil --proxy` to check for residual system proxies left by a killed client and restore only the affected network service.
- **Homebrew vs. standalone paths**: Apple Silicon (`/opt/homebrew`) and Intel (`/usr/local`) Homebrew prefixes differ; keep standalone Smart binaries separated from package-manager-managed files.
- **KeepAlive lifecycle**: Because `com.mihomo.daemon.plist` sets `KeepAlive=true`, killing the process causes `launchd` to respawn it immediately—use `bootout` to stop, `bootstrap` to start, `kickstart -k` to restart, and `launchctl print` for unprivileged status checks.
- **Log maintenance & rotation**: `com.mihomo.daemon.plist` writes stdout/stderr to `/var/log/mihomo.stdout.log` and `/var/log/mihomo.stderr.log`. Under `log-level: info`, clear or rotate logs in place (`sudo truncate -s 0 /var/log/mihomo.stdout.log` or a `/etc/newsyslog.d/` rule followed by a restart) rather than removing the file while Mihomo is running—unlinking an open log file leaves the daemon writing to a deleted inode until `sudo launchctl kickstart -k system/com.mihomo.daemon` recreates it.

## Verify

1. Open Zashboard at [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) and verify your configured visible groups, loaded providers, and logs (`/var/log/mihomo.stdout.log` / `/var/log/mihomo.stderr.log`).
2. Complete immediate checks now (TUN DNS registration via `scutil --dns`, real DNS/HTTP resolution, and disabling legacy GUI auto-start while keeping it installed for rollback). Verify environment-dependent items when conditions arise—mark unverified items as pending rather than blocking normal delivery or claiming them verified:
   - **Clean DNS restoration**: After stopping (`launchctl bootout`), `scutil --dns` cleanly restores the original DHCP/manual DNS servers.
   - **Sleep / wake cycle**: Lid-close sleep and wake recovers TUN routing and DNS automatically without restarting the daemon.
   - **Wi-Fi / interface switch**: Switching Wi-Fi networks or docking/undocking Ethernet preserves connectivity and updates upstream DHCP DNS.
   - **Captive Portal**: Verify hotel/campus login portals open normally on real networks (`fake-ip-filter` only avoids Fake-IP mapping and does not by itself guarantee `DIRECT` routing).

## Update

- **Config template or private settings**: pull updates (`git pull --ff-only`) and re-run `render.py --devices <private-spec> --target macos`. If the effective configuration changed (or runtime state requires a reload), follow the candidate validation, ACL, and atomic replacement steps above and run `sudo launchctl kickstart -k system/com.mihomo.daemon`; skip replacing and restarting when unchanged.
- **Mihomo binary or core switch**: back up `config.yaml`, the previous binary, and `com.mihomo.daemon.plist`, stage and validate the candidate config with the target binary, replace the binary (from Homebrew/official releases for Standard or `Prerelease-Alpha` for Smart—never overwrite Smart with official `release`), then restart via `kickstart -k` (or `bootout` + `bootstrap` + `kickstart -k` if `com.mihomo.daemon.plist` changed).

## Service Control

```bash
# Start (load if unloaded)
sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.daemon.plist

# Stop (required under KeepAlive=true)
sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist

# Restart (or bootout + bootstrap when troubleshooting Native DNS/TUN)
sudo launchctl kickstart -k system/com.mihomo.daemon

# Status (unprivileged)
launchctl print system/com.mihomo.daemon
```

## Uninstall / Rollback

- **Core switch rollback**: restore the backed-up `config.yaml`, previous binary, and `com.mihomo.daemon.plist` (`ProgramArguments`), then `sudo launchctl bootout` / `bootstrap` / `kickstart`.
- **Full uninstall**:

  ```bash
  sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist
  sudo rm -f /Library/LaunchDaemons/com.mihomo.daemon.plist
  ```

Confirm `scutil --dns` has restored your normal DNS before re-enabling your previous proxy client.
