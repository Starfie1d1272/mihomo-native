# Linux Deployment (Native Mihomo + systemd)

1. Install the Mihomo binary to `/usr/local/bin/mihomo` and verify version (`>= v1.19.33`).
2. Render `dist/linux.yaml` locally and copy it into place with `0600` permissions:

    sudo install -d -m 755 /etc/mihomo
    sudo install -m 600 dist/linux.yaml /etc/mihomo/config.yaml

3. Validate the configuration **before** enabling the service:

    sudo /usr/local/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml

4. Install and start the systemd unit:

    sudo install -m 644 deploy/linux/mihomo.service /etc/systemd/system/mihomo.service
    sudo systemctl daemon-reload
    sudo systemctl enable --now mihomo
    sudo systemctl status mihomo
