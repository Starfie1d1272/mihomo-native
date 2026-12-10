# Windows Native Deployment (WinSW)

1. Place official Mihomo (v1.19.33+, renamed to `mihomo.exe`), `winsw.exe`, `deploy/windows/mihomo-winsw.xml`, and rendered `windows.yaml` (as `config.yaml`) in the same folder (optionally add `BundleMRS.7z` for offline cold start).
2. From an elevated PowerShell prompt in that folder:

    .\winsw.exe install mihomo-winsw.xml
    .\winsw.exe start mihomo-winsw.xml
    .\mihomo.exe -t -d .

3. Verify Zashboard at `http://127.0.0.1:9090/ui`, LAN/EasyTier exclusions, and reboot recovery before uninstalling any GUI client.
