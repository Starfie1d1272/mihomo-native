# Optional Zashboard Running History

[Zashboard Recorder](https://github.com/Starfie1d1272/zashboard) is a separately released service. Mihomo Native still runs without it or the web panel. A Recorder can observe multiple authorized, reachable Standard or Smart Controllers without modifying them, starting a second core, performing extra health checks, or enabling Smart training collection.

## Enable on a managed device

1. In the same recommendation pass as **Zashboard dashboard**, offer **Running History** as a separate choice. Reuse an existing Recorder where possible: confirm ownership, the actual Controller and its existing stable Recorder backend ID. A Recorder on an already-authorized host can cover several Controllers it can reach. Do not spread or rebind an existing history to a different Controller, duplicate a daemon, or open a Controller port just for history.
2. If it needs installation and the operator is authorized to manage the host, perform the following steps as one deployment operation. Confirm OS/CPU, current service manager, storage, package provenance, and the recorder's exact config location. Controller access by itself **does not** authorize installation or privileged operations. A static dashboard without a host deployment capability uses the independent installer and pairing procedure from Zashboard.
3. Select the official `recorder-v1.x.y` tagged release from [Zashboard Releases](https://github.com/Starfie1d1272/zashboard/releases), not the dashboard's `latest` UI archive, and confirm it exists before offering deployment. Use the platform asset `zashboard-recorder_{linux|darwin|windows}_{amd64|arm64}[.exe]` and check that its local SHA256 matches the exact filename in that release's `SHA256SUMS` before executing. Unsupported CPU/OS or missing release: leave the proxy intact and retain the browser's local history; do not fetch an unverified build. On OpenWrt/OpenClash check real `/overlay` free space, set the Recorder budget to fit the measured available persistent storage, and recheck its observed usage under load. Retention can be shorter than the requested window when the budget fills. Do not change DNS/firewall.
4. Set up the service's private config/data directory and its dedicated account as below. Create the config as the Recorder service owner with `zashboard-recorder init --config PATH` if it does not already exist. To register an already-running local Native Controller, use the confirmed active Mihomo config (PyYAML is already a Native dependency):

   ```sh
   python3 skills/mihomo/scripts/register_history.py \
     --mihomo-config ACTIVE_MIHOMO_CONFIG --recorder-bin VERIFIED_RECORDER_BINARY \
     --recorder-config RECORDER_CONFIG --id STABLE_ID
   ```

   If the dedicated Recorder account cannot read the active Native config on POSIX, run the helper under existing administrator authorization with `--service-user RECORDER_ACCOUNT`. It reads the core config as the authorized caller, then drops user, group and supplementary groups for the Recorder child. Root invocations must supply `--service-user` whenever the existing configuration belongs to a non-root account, even if root can already read both configs. Keep the existing Recorder config owned by the dedicated account; do not grant it access to the whole Mihomo config. On Windows use the protected `data` directory ACL below so LocalService keeps access after atomic replacement.

   The helper verifies the active config's local Controller against `/version` before registration, passes its secret only in the Recorder child process's environment, and does not read or guess a remote config. For a previously authorized remote Controller, or a host without Python/PyYAML, run `zashboard-recorder add --config PATH --id STABLE_ID --url CONTROLLER --secret-env MIHOMO_CONTROLLER_SECRET` directly from an authorized terminal, resolving the existing secret locally into the process environment. Omit `--secret-env` for an existing unauthenticated loopback Controller. Pass `--connections` only when detailed observed connections are authorized for that backend (especially shared gateways); passive health/state observation works without it. Do not change the live Mihomo config for this step.
5. Start **only Recorder** using the platform service manager. After adding a backend to an existing Recorder, restart only that Recorder to load the added backend. The recorder API should remain on loopback unless the operator already has an authorized transport. Run a read-only query on the Recorder host after it has collected a sample. Confirm it is watching the expected Controller, not counting repeated polls as additional probes, and that the existing Mihomo process/config did not change. A running supervisor alone does not prove Controller coverage.
6. If the user chose Zashboard, complete pairing as the final step of the same authorized deployment, after the Recorder service and query are verified. For an already-registered **local Native Controller**, run:

   ```sh
   python3 skills/mihomo/scripts/pair_history.py \
     --mihomo-config ACTIVE_MIHOMO_CONFIG --recorder-bin VERIFIED_RECORDER_BINARY \
     --recorder-config RECORDER_CONFIG --id STABLE_ID \
     --dashboard-url EXACT_DASHBOARD_URL
   ```

   Supply the same `--service-user` when an authorized POSIX administrator is acting for an existing non-root Recorder owner. The helper verifies the active Controller, running Recorder capabilities and history query; a valid-empty history can wait for its first sample. It derives the exact HTTPS or loopback origin, uses the official short-lived `pair --managed-link` grant when the verified Recorder, Dashboard and selected Controller are local loopback endpoints, and opens the Dashboard in a verified original user session. The Dashboard binds automatically to its matching active Controller, commits authorization privately, verifies history, and acknowledges the short-lived request. The helper waits for the owner CLI's JSON `pair-status` result and returns success only on `bound`; `issued`, `exchanged` or `unverified` are incomplete (nonzero exit). Existing authorized origins still prove this browser profile using a managed grant; healthy bindings retain their original tokens and authority. The same owner CLI is available to independent local Zashboard installations. If the installed Recorder lacks managed grants or the authorized route is remote, the helper reports browser binding unverified; the Agent can still query the Recorder directly using the existing authorized CLI. Do not ask the user for a second click or claim an unverified browser connection. An unexpired pending grant is not overwritten in this serialized deployment flow. Do not run other pairing commands concurrently: the standalone Recorder CLI maintains a single pending grant and can replace it.

   On a headless/elevated host without a verified user browser session, use `--link-only` from an authorized private caller, open the returned link in the original user's browser, and never save it to logs or reports. No GUI or privilege changes are required for Agent-only history. Pairing failure does not change the proxy or stop the Recorder.

   For an existing remote Controller or explicitly verified reverse-proxy alias, retain the independent authorized `zashboard-recorder pair --config PATH --id STABLE_ID --origin DASHBOARD_ORIGIN --link --dashboard DASHBOARD_URL` procedure. When needed, use `--controller-alias EXACT_DASHBOARD_CONTROLLER_URL` only after both addresses have been independently verified as the same Controller; the local helper accepts only an already registered alias. Keep the grant private and readable by the Recorder owner. A remote Recorder needs an existing authorized HTTPS endpoint or local forward reachable from the browser; never expose a public listener for history. A Controller credential does not grant Recorder or installation permissions, and a static stock dashboard cannot install a service itself. Use the independent installer when Native has no host deployment authorization.

If a recorder is independently managed by an existing installer, use that owner's lifecycle instead of copying a Native service template over it.

## Native service templates

Install templates only if Native owns the new service. All paths below are examples tied to the matching templates; adapt the template and private paths together if a different path is already managed.

| Platform | Template and service owner | Lifecycle commands |
|---|---|---|
| Linux (systemd) | [zashboard-recorder.service](linux/zashboard-recorder.service). Admin-owned binary at `/usr/local/bin/zashboard-recorder`, dedicated non-login user/group `zashboard-recorder`, private state at `/var/lib/zashboard-recorder` (0700, writable only by service account and administrator). Initialize and register as the service account. | Install the unit in `/etc/systemd/system/`, `systemctl daemon-reload`, then `systemctl enable --now zashboard-recorder`. Stop with `systemctl stop zashboard-recorder`; disable before removing the unit, then reload. |
| macOS (launchd) | [com.zashboard.recorder.plist](macos/com.zashboard.recorder.plist). Replace the `UserName` placeholder with an existing non-admin service account or authorized non-root owner, before bootstrap. Keep the binary and completed plist admin-owned; private state at `/Library/Application Support/zashboard-recorder` owned by that service account (0700). | Install the root-owned plist in `/Library/LaunchDaemons/`, validate it with `plutil -lint`, then `launchctl bootstrap system /Library/LaunchDaemons/com.zashboard.recorder.plist`. For stopping/removing, `launchctl bootout system/com.zashboard.recorder`. |
| Windows (WinSW) | [zashboard-recorder-winsw.xml](windows/zashboard-recorder-winsw.xml). Verified WinSW **v2.14.2** binary (the XML uses the v2 service account schema) copied as `zashboard-recorder-winsw.exe` next to the XML and recorder EXE in a protected admin-owned installation directory. Give LocalService (SID `S-1-5-19`) read/execute there and modify only on its separate `data` directory; keep Administrators/SYSTEM access and remove broad inherited access from private data. The XML runs the recorder as LocalService, not LocalSystem. | Install and verify the identity as below before enabling autostart. Only use this wrapper for `stop` and `uninstall`. |
| OpenWrt / OpenClash (procd) | [zashboard-recorder.init](openwrt/zashboard-recorder.init). Root-owned executable at `/usr/bin/zashboard-recorder`, dedicated low-privilege user `zashboard-recorder`, private state in `/etc/zashboard-recorder` or an authorized persistent volume (update the template if relocated). | Install the init script as `/etc/init.d/zashboard-recorder` (0755), then invoke it with `enable` and `start`. Use the same script's `stop` and `disable` before removal. Do not invoke the Mihomo or OpenClash init script. |

### Windows: verify the installed service account before starting

The supplied XML installs with Manual startup. Use the pinned WinSW v2.14.2 binary, verified before installation; do not substitute a v3 wrapper. In elevated PowerShell in the protected installation directory:

```powershell
.\zashboard-recorder-winsw.exe install
if ($LASTEXITCODE -ne 0) { throw "Recorder service installation failed" }
$service = Get-CimInstance Win32_Service -Filter "Name='ZashboardRecorder'"
if (-not $service) { throw "Recorder service not installed" }
try {
    $identity = [System.Security.Principal.NTAccount]::new($service.StartName)
    $sid = $identity.Translate([System.Security.Principal.SecurityIdentifier]).Value
} catch {
    throw "Recorder service account could not be verified; do not start"
}
if ($sid -ne 'S-1-5-19') { throw "Recorder service account mismatch; do not start" }
Set-Service -Name ZashboardRecorder -StartupType Automatic -ErrorAction Stop
.\zashboard-recorder-winsw.exe start
if ($LASTEXITCODE -ne 0) { throw "Recorder service start failed" }
```

If the identity cannot be resolved or differs, leave the service stopped and correct the Recorder installation before enabling it; do not fall back to LocalSystem. Repeat the verification after any service reinstallation or wrapper change.

Use only the Recorder owner's config for add/pair/init. Keep its credentials and data restricted to the owner/administrator; do not loosen config permissions to make agent queries work. For operator or Agent read-only access, grant a backend-scoped Recorder read token rather than access to its admin config or the Controller secret.

### Update, stop, and remove independently

- **Add later:** works with an already-running Mihomo service. Keep its process and rendered config unchanged.
- **Update:** verify the replacement asset first. Stop only Recorder, keep the existing backend IDs/config/database, replace only the Recorder binary, start it and check a new observation. If the release supports rollback with the same storage schema, keep one verified previous binary until this check succeeds. Never downgrade a migrated database blindly.
- **Stop / uninstall:** stop and disable only the Recorder service, then remove its own template/wrapper/binary as needed. Preserve its private config/history for reinstalls unless the user explicitly asks to erase them. Uninstalling Recorder does not disable Mihomo, the Dashboard, subscriptions or rules.

## Read history without the browser

Use the existing scoped authorization on the Recorder host (for a remote host, use its authorized execution channel). Do not ask the user to export records.

```sh
zashboard-recorder query --config PATH --id STABLE_ID \
  --from 2026-01-03T08:00:00Z --to 2026-01-03T11:00:00Z --limit 100
```

The owner-local CLI uses Recorder authorization. An Agent without access to the admin config can use a separately granted backend read token:

```sh
zashboard-recorder query --url http://127.0.0.1:9877   --token-env ZASHBOARD_HISTORY_READ_TOKEN --id STABLE_ID --limit 100
```

Load the token from the authorized source directly into the process environment without printing or pasting it into the command. For remote use, use an existing authorized local forward or an explicitly authorized HTTPS endpoint. Query the requested interval, baseline and sampling coverage, not the panel tab's latest state. See the [Skill](../skills/mihomo/SKILL.md#running-history) for interpretation. The recorder observes Controller data when it can reach it; a polling window may miss short connections. Absence of a record is not proof of no activity.
