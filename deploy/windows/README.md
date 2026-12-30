# Windows Deployment (Native Mihomo + WinSW)

Optional [local route overrides](../routes/README.md) are an explicit staged opt-in; ordinary deployment is unchanged.

Optional [Running History](../running-history.md) uses its own Recorder service. Enable or update it independently; no Mihomo, OpenClash, or firewall changes are needed.

## Requirements

- **Standard core (`core: standard`)**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) Windows binary (`>= v1.19.33`, matching x64 or ARM64).
- **Smart core (`core: smart`)**: [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`mihomo-windows-amd64-alpha-smart-{sha}.zip` or `mihomo-windows-arm64-alpha-smart-{sha}.zip`; match the actual release assets list and verify SHA256 before running). See [`../core-selection.md`](../core-selection.md).
- Stable [WinSW](https://github.com/winsw/winsw/releases) binary (recommended: latest stable **v2.14.2** x64; no v3 prerelease features are required).
- Rendered `dist/windows.yaml` from `render.py --devices <private-spec> --target windows`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Install & Validate

1. Create `C:\ProgramData\mihomo\` and restrict its NTFS permissions to `SYSTEM` and `Administrators` (full control), while granting the installing device owner read-only `(R)` on `config.yaml` so local unprivileged diagnostics can inspect active `listeners` without running agents as Administrator. Back up any existing `config.yaml` first.
2. Place the following files in `C:\ProgramData\mihomo\` (WinSW bundled mode automatically loads the XML matching the `.exe` basename):
   - `mihomo.exe`
   - `mihomo-winsw.exe` (WinSW x64 binary, renamed)
   - `mihomo-winsw.xml` (copied from `deploy/windows/mihomo-winsw.xml`)
   - `config.yaml.new` (rendered `dist/windows.yaml`, staged for validation before replacing `config.yaml`)
   - `BundleMRS.7z` (optional, for offline cold start; subscription providers still need initial fetch capability or an existing cache)
   - `ui/` (optional, pre-staged Zashboard static assets if offline cold start is needed or `/ui/` is not auto-populated)

3. In an elevated PowerShell window, set the owner read-only ACL on `config.yaml.new` (set `$OwnerUser` to your desktop login account if you elevated with a separate admin account), validate the candidate config **before** replacing `config.yaml` or starting the service, then move it into place:

   ```powershell
   cd C:\ProgramData\mihomo
   $OwnerUser = $env:USERNAME
   icacls .\config.yaml.new /inheritance:r /grant:r "SYSTEM:(F)" "Administrators:(F)" "${OwnerUser}:(R)"
   if ($LASTEXITCODE -ne 0) { throw "Failed to set read-only ACL for $OwnerUser on config.yaml.new" }
   .\mihomo.exe -t -d C:\ProgramData\mihomo -f .\config.yaml.new
   if ($LASTEXITCODE -eq 0) {
       Move-Item -Force .\config.yaml.new .\config.yaml
   }
   ```

## Start

```powershell
.\mihomo-winsw.exe install
.\mihomo-winsw.exe start
.\mihomo-winsw.exe status
```

## Windows Operational Notes

- **Native PowerShell & paths**: Prefer native PowerShell with native absolute paths and UTF-8 output for Windows services, ACLs, registry, and filesystem operations; avoid passing MSYS/Git Bash `/tmp` paths to native Windows executables.
- **Privilege scoping & UAC**: Keep prep steps (clone, download, render) unprivileged, and batch authorized privileged install steps under normal UAC to minimize repeated prompts—do not run coding agents permanently as Administrator.
- **Restricted NTFS ACLs**: Keep `C:\ProgramData\mihomo\` restricted to `SYSTEM` and `Administrators` (full control) while granting the desktop owner read-only `(R)` on `config.yaml` (applied to `config.yaml.new` before atomic `Move-Item -Force`). Non-elevated reads of caches or WinSW logs returning Access Denied are still expected—prefer the Controller API and bundled scripts for routine checks, and elevate on demand when reading redacted logs.
- **Migrating legacy clients**: Enumerate and stop/disable the previous client's GUI, core process, TUN, system proxy, Windows services, scheduled tasks, and startup entries (for example, Clash Verge Rev's service and scheduled task), recording original startup types and keeping the installation intact for rollback. Note that MSIX-packaged / sandboxed tools (or Store-installed shells) may redirect `%APPDATA%` / `%LOCALAPPDATA%` writes to `Packages\<PFN>\LocalCache\Roaming`, so verify the active client's real data directory via its running process or Controller API rather than assuming `%APPDATA%` is shared. Remind the user not to launch the legacy GUI's TUN or system proxy concurrently.
- **Zashboard 404**: If `/ui/` returns 404 while the Controller responds, follow the UI recovery workflow in `skills/mihomo/SKILL.md` (`POST /upgrade/ui` first, then manual extraction of the latest [`Starfie1d1272/zashboard`](https://github.com/Starfie1d1272/zashboard/releases/latest) `dist.zip`—no core restart needed).

## Verify

1. Open Zashboard at [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) and verify your configured visible groups, loaded providers, and active TUN routing.
2. Confirm immediate checks now (DNS resolution, domestic direct downloads, AI egress, and disabling legacy GUI auto-start while keeping it installed for rollback). Report full reboot auto-start as pending until the next normal Windows reboot (do not claim auto-start is verified prior to rebooting, and do not block normal delivery).

## Update

- **Config template or private settings**: pull updates (`git pull --ff-only`) and re-run `render.py --devices <private-spec> --target windows`. If the effective configuration changed (or runtime state requires a reload), follow the candidate validation, ACL, and atomic replacement steps above and run `.\mihomo-winsw.exe restart`; skip replacing and restarting when unchanged.
- **Mihomo binary or core switch**: back up `config.yaml`, `mihomo.exe`, and `mihomo-winsw.xml`, stage the new binary (e.g. `mihomo.exe.new`) and validate `config.yaml.new` with it first, then run `.\mihomo-winsw.exe stop`, replace `mihomo.exe` and `config.yaml`, and run `.\mihomo-winsw.exe start`.

## Service Control

In an elevated PowerShell window (or using `.\mihomo-winsw.exe start|stop|restart|status` in `C:\ProgramData\mihomo`):

```powershell
Start-Service mihomo
Stop-Service mihomo
Restart-Service mihomo
Get-Service mihomo
```

## Uninstall / Rollback

- **Core switch rollback**: run `.\mihomo-winsw.exe stop`, restore `config.yaml.bak` → `config.yaml`, the previous `mihomo.exe`, and `mihomo-winsw.xml` if changed, then run `.\mihomo-winsw.exe start`.
- **Full uninstall**:

  ```powershell
  cd C:\ProgramData\mihomo
  .\mihomo-winsw.exe stop
  .\mihomo-winsw.exe uninstall
  ```

Re-enable your previous proxy client or restore your backed-up configuration as needed.
