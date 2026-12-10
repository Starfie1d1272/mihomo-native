# Linux Deployment (Native Mihomo + systemd)

1. Install the official Mihomo binary (`>= v1.19.33`) to `/usr/bin/mihomo` (matching `ExecStart` in `deploy/linux/mihomo.service`; if you install it elsewhere such as `/usr/local/bin/mihomo`, update `ExecStart` accordingly).
2. Create the Mihomo HomeDir and copy your rendered `dist/linux.yaml` with `0600` permissions:

   ```bash
   sudo install -d -m 755 /etc/mihomo
   sudo install -m 600 dist/linux.yaml /etc/mihomo/config.yaml
   ```

3. **Offline cold-start (`BundleMRS.7z`)**: On first deployment, download `BundleMRS.7z` from the official MetaCubeX `meta-rules-dat` releases and place it inside `/etc/mihomo` (the `-d` HomeDir). Subscription providers still require initial fetch capability or an existing cache.
4. Validate the configuration **before** enabling or starting the service:

   ```bash
   sudo /usr/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml
   ```

5. Install and start the systemd unit:

   ```bash
   sudo install -m 644 deploy/linux/mihomo.service /etc/systemd/system/mihomo.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now mihomo
   sudo systemctl status mihomo
   ```
