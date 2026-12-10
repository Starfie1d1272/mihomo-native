# Windows Deployment (Native Mihomo + WinSW)

1. Place `mihomo.exe` (`>= v1.19.33`), `dist/windows.yaml` (renamed to `config.yaml`), `deploy/windows/mihomo-winsw.xml`, and `WinSW-x64.exe` (renamed to `mihomo-winsw.exe`) in `C:\ProgramData\mihomo\`.
2. In an elevated PowerShell window, validate the config **before** installing the service:

    cd C:\ProgramData\mihomo
    .\mihomo.exe -t -d C:\ProgramData\mihomo -f C:\ProgramData\mihomo\config.yaml

3. Install and start the Windows service using WinSW bundled mode (the executable automatically reads `mihomo-winsw.xml`):

    .\mihomo-winsw.exe install
    .\mihomo-winsw.exe start
    .\mihomo-winsw.exe status
