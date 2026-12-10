# macOS Deployment (Native Mihomo + launchd)

1. Install Mihomo (`>= v1.19.33`). On Apple Silicon Homebrew installs to `/opt/homebrew/bin/mihomo`; on Intel Macs it is `/usr/local/bin/mihomo`. Make sure `ProgramArguments` in `deploy/macos/com.mihomo.service.plist` matches your binary path.
2. Copy the rendered config with `0600` permissions and validate **before** loading the daemon:

    sudo install -d -m 755 /etc/mihomo
    sudo install -m 600 dist/macos.yaml /etc/mihomo/config.yaml
    sudo /opt/homebrew/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml

3. Install and bootstrap the LaunchDaemon:

    sudo install -m 644 deploy/macos/com.mihomo.service.plist /Library/LaunchDaemons/com.mihomo.service.plist
    sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.service.plist
    sudo launchctl kickstart -k system/com.mihomo.service

To stop or unload later:

    sudo launchctl bootout system /Library/LaunchDaemons/com.mihomo.service.plist
