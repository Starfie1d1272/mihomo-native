# macOS Native Deployment (launchd + dns-mode: native)

1. Install official Mihomo (v1.19.33+) at `/usr/local/bin/mihomo`.
2. Copy rendered `dist/macos.yaml` to `/Library/Application Support/mihomo/config.yaml` (optionally place `BundleMRS.7z` alongside for offline cold start).
3. Load `deploy/macos/com.mihomo.daemon.plist` as a root LaunchDaemon.

## Verification Checklist Before Retiring GUI

- `mihomo -t -d "/Library/Application Support/mihomo"` exits `0`.
- Zashboard loads at `http://127.0.0.1:9090/ui` with 8 visible groups.
- System DNS registers on start and restores cleanly on stop.
- Sleep/wake, Wi-Fi switching, and public Wi-Fi captive portals recover without manual DNS edits.
- Loopback fixed-egress ports (`20001` / `20081` / `20049`) route to their bound egress groups.
