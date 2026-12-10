# Windows Deployment (Native Mihomo + WinSW)

## Requirements

- **Standard core (default)**: Official [Mihomo](https://github.com/MetaCubeX/mihomo/releases) Windows binary (`>= v1.19.33`, matching x64 or ARM64).
- **Smart core (optional, `core: smart`)**: [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (`windows-amd64.zip` or `windows-arm64.zip`). See [`../core-selection.md`](../core-selection.md).
- Stable [WinSW](https://github.com/winsw/winsw/releases) binary (recommended: latest stable **v2.14.2** x64; no v3 prerelease features are required).
- Rendered `dist/windows.yaml` from `render.py --devices <private-spec> --target windows`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Install & Validate

1. Create `C:\ProgramData\mihomo\` and restrict its NTFS permissions so only `Administrators` and `SYSTEM` can read/write `config.yaml` (which contains subscription URLs and optional controller secret). Back up any existing `config.yaml` first.
2. Place the following files in `C:\ProgramData\mihomo\` (WinSW bundled mode automatically loads the XML matching the `.exe` basename):
   - `mihomo.exe`
   - `mihomo-winsw.exe` (WinSW x64 binary, renamed)
   - `mihomo-winsw.xml` (copied from `deploy/windows/mihomo-winsw.xml`)
   - `config.yaml.new` (rendered `dist/windows.yaml`, staged for validation before replacing `config.yaml`)
   - `BundleMRS.7z` (optional, for offline cold start; subscription providers still need initial fetch capability or an existing cache)

3. In an elevated PowerShell window, validate the candidate config **before** replacing `config.yaml` or starting the service, then move it into place:

   ```powershell
   cd C:\ProgramData\mihomo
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

## Verify

1. Open Zashboard at [`http://127.0.0.1:9090/ui/`](http://127.0.0.1:9090/ui/) and verify all 8 visible groups, loaded providers, and active TUN routing.
2. Confirm DNS resolution, domestic direct downloads, AI egress, and service auto-start after a reboot before retiring any previous GUI client.

## Update

- **Config template or private settings**: pull updates (`git pull --ff-only`), re-run `render.py --devices <private-spec> --target windows`, follow the candidate validation and replacement steps above, then run `.\mihomo-winsw.exe restart`.
- **Mihomo binary or core switch**: back up `config.yaml`, `mihomo.exe`, and `mihomo-winsw.xml`, stage the new binary (e.g. `mihomo.exe.new`) and validate `config.yaml.new` with it first, then run `.\mihomo-winsw.exe stop`, replace `mihomo.exe` and `config.yaml`, and run `.\mihomo-winsw.exe start`.

## Stop / Restart

```powershell
.\mihomo-winsw.exe restart
.\mihomo-winsw.exe stop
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
