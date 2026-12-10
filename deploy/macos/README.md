# macOS Deployment (Native Mihomo + launchd)

1. Install the official Mihomo binary (`>= v1.19.33`) to `/usr/local/bin/mihomo` (matching `ProgramArguments` in `deploy/macos/com.mihomo.daemon.plist`). On Apple Silicon, if you install via Homebrew (`/opt/homebrew/bin/mihomo`), either symlink it to `/usr/local/bin/mihomo` or update `ProgramArguments` in the plist to match.
2. Create the Mihomo HomeDir (`/Library/Application Support/mihomo`) and copy your rendered `dist/macos.yaml` with `0600` permissions:

   ```bash
   sudo install -d -m 755 "/Library/Application Support/mihomo"
   sudo install -m 600 dist/macos.yaml "/Library/Application Support/mihomo/config.yaml"
   ```

3. **Offline cold-start (`BundleMRS.7z`)**: On first deployment, download `BundleMRS.7z` from the official MetaCubeX `meta-rules-dat` releases and place it inside `/Library/Application Support/mihomo` (the `-d` HomeDir). Subscription providers still require initial fetch capability or an existing cache.
4. Validate the configuration **before** loading the LaunchDaemon:

   ```bash
   sudo /usr/local/bin/mihomo -t -d "/Library/Application Support/mihomo" -f "/Library/Application Support/mihomo/config.yaml"
   ```

5. Install and bootstrap the LaunchDaemon (`com.mihomo.daemon`):

   ```bash
   sudo install -m 644 deploy/macos/com.mihomo.daemon.plist /Library/LaunchDaemons/com.mihomo.daemon.plist
   sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.daemon.plist
   sudo launchctl kickstart -k system/com.mihomo.daemon
   ```

   To stop and unload later:

   ```bash
   sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.daemon.plist
   ```

## Native `dns-mode: native` Acceptance Checklist

Verify all of the following before retiring any GUI wrapper (such as Clash Verge Rev):

- **System DNS registration**: `scutil --dns` shows Mihomo's listener (`127.0.0.1:1053`) active on the primary network service while running.
- **Clean DNS restoration**: After `launchctl bootout`, `scutil --dns` cleanly restores the original DHCP/manual DNS servers without leaving stale `127.0.0.1` entries.
- **Sleep / wake cycle**: Lid-close sleep and wake recovers TUN routing and DNS resolution automatically without restarting the daemon.
- **Wi-Fi / interface switch**: Switching Wi-Fi networks or docking/undocking Ethernet preserves connectivity and updates upstream DHCP DNS.
- **Captive Portal**: Hotel/campus login portals open normally (bypassed via `fake-ip-filter`).
