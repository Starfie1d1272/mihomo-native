# Windows Deployment (Native Mihomo + WinSW)

1. Create `C:\ProgramData\mihomo\` and restrict its NTFS ACLs so only `Administrators` and `SYSTEM` can read/write `config.yaml` (which contains subscription URLs and optional controller secret).
2. Place the following files in `C:\ProgramData\mihomo\` (WinSW bundled mode automatically reads the XML matching the `.exe` basename):
   - `mihomo.exe` (official Mihomo `>= v1.19.33`)
   - `mihomo-winsw.exe` (WinSW v3+ x64 binary, renamed)
   - `mihomo-winsw.xml` (from `deploy/windows/mihomo-winsw.xml`)
   - `config.yaml` (rendered `dist/windows.yaml`, renamed)
   - `BundleMRS.7z` (from the official MetaCubeX `meta-rules-dat` releases, for offline cold-start; subscription providers still require initial fetch capability or an existing cache)
3. In an elevated PowerShell window, validate the configuration **before** installing the service:

   ```powershell
   cd C:\ProgramData\mihomo
   .\mihomo.exe -t -d C:\ProgramData\mihomo -f C:\ProgramData\mihomo\config.yaml
   ```

4. Install and start the Windows service:

   ```powershell
   .\mihomo-winsw.exe install
   .\mihomo-winsw.exe start
   .\mihomo-winsw.exe status
   ```

5. To stop or uninstall later:

   ```powershell
   .\mihomo-winsw.exe stop
   .\mihomo-winsw.exe uninstall
   ```
