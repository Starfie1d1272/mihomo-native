# Linux Native Deployment (systemd)

1. Install official Mihomo (v1.19.33+) at `/usr/bin/mihomo`.
2. Copy rendered `dist/linux.yaml` to `/etc/mihomo/config.yaml` (optionally place `BundleMRS.7z` in `/etc/mihomo/` for offline cold start).
3. Install and enable the systemd unit:

    sudo install -d -m 755 /etc/mihomo
    sudo install -m 600 dist/linux.yaml /etc/mihomo/config.yaml
    sudo install -m 644 deploy/linux/mihomo.service /etc/systemd/system/mihomo.service
    sudo systemctl daemon-reload
    sudo systemctl enable --now mihomo

4. Verify with `mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml` and open Zashboard at `http://127.0.0.1:9090/ui`.
