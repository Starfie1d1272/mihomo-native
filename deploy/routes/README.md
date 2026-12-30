# Local route overrides (opt-in)

A device can reserve a few isolated route slots with its private render spec:

```yaml
devices:
  linux:
    # existing settings...
    route-overrides:
      provider-slots: 2  # per configured provider
      static-slots: 2    # DIRECT and configured static proxies
```

Omit the setting to retain the exact existing configuration. Slot identity is stable across provider reorder; total capacity is 1–32. Each slot is a hidden manual Selector (no new health check) and an initially empty local classical-rule provider. Local/private rules remain first; opt-in domain rules precede ordinary extra/service/China rules. The CLI may reuse a slot for domains targeting the same node, rather than one slot per domain.

Rendering emits `dist/<device>.yaml` and `dist/<device>.routes.json`. The sidecar includes the exact rendered file SHA-256, local controller address and slot identities, never credentials. It is not the live lease state. The regular Native configuration remains authoritative. A local permanent override is a lease without an expiry; temporary overrides expire through the native scheduler. Do not sync a device's live lease files to another device. The feature is for a local, provisioned Native installation, not remote Controller-only profiles or OpenClash.

## One-time preparation (Linux/macOS)

Use the reviewed matching Zashboard executable including `routes provision/reconcile`. Administrator provisioning is explicit and requires the existing Native service to be stopped, its existing config and service metadata backed up, and its scheduler also stopped on reprovision. Do not run a downloaded arbitrary binary as administrator.

1. Stage the rendered candidate and its matching sidecar as `config.yaml.new` and `config.yaml.new.routes.json` in the existing protected Native HomeDir (root-owned, mode 0600, no writable third-party ACL). On Linux this is `/etc/mihomo`; on macOS it is `/Library/Application Support/mihomo`. Keep the old active config intact. Stop the route path/timer/service as well on Linux, or boot out the route reconciliation job on macOS before reprovisioning. The provisioner rejects an active service or scheduler and does not accept an untrusted existing route ACL.
2. Run `sudo deploy/routes/provision-posix.sh OWNER_UID /path/to/reviewed/zashboard VERIFIED_BINARY_SHA256 "$HOME_DIR/config.yaml.new" "$HOME_DIR/config.yaml.new.routes.json" [ROOT_PRIVATE_TOKEN_FILE]`. Determine the actual desktop UID before elevation and use the digest of the reviewed matching executable; the protected copy must match before execution. This requires trusted system Python 3; Linux additionally needs `getfacl`, `setfacl` and systemd. If the controller uses a secret, the optional input is a root-private local file containing the exact token, not a command-line token. Never include credentials in the sidecar or use an environment variable containing the token.
3. Validate the candidate using the actual Native binary and HomeDir (`mihomo -t -d "$HOME_DIR" -f "$HOME_DIR/config.yaml.new"`). Install the corresponding startup and periodic hooks below before activating the validated config. The normal deployment then atomically replaces the live config and starts the core. Inspect a real CLI receipt/readback before claiming the feature ready.

The protected `route-overrides/` directory is owned by the service account (root). Its `manifest.json`, `state.json` and `receipts/` are owner-readable; only the bounded `requests/` inbox is owner-writable. `slots/`, `processing/` and credentials are private to the service. The Zashboard executable owns the durable state, operation lock, request validation, expiry, and receipt. The renderer does not replace slot files or leases. Reprovision must preserve compatible existing leases; clear incompatible occupied slots explicitly.

### Linux systemd hooks

Install reviewed files as root in the systemd directory (not the user-writable checkout):

```sh
sudo install -d -m 0755 /etc/systemd/system/mihomo.service.d
sudo install -m 0644 deploy/routes/mihomo-route-overrides.conf /etc/systemd/system/mihomo.service.d/route-overrides.conf
sudo install -m 0644 deploy/routes/mihomo-route-overrides.{service,path,timer} /etc/systemd/system/
sudo systemctl daemon-reload
# After successful config validation and installation:
sudo systemctl start mihomo.service
sudo systemctl enable --now mihomo-route-overrides.path mihomo-route-overrides.timer
```

The startup hook clears inactive/stale payload before the core can use cached selections. The post-start attempt is non-fatal if the controller is not ready yet; the timer retries reconciliation. The path watcher reacts to inbox changes, and the timer reconciles approximately every 30 seconds while the system is awake. Actual expiry depends on the scheduler and controller being operational; it is not a precise-second guarantee.

### macOS launchd hooks

The provided wrapper matches the repository's default `/usr/local/bin/mihomo` core and HomeDir. If your actual service uses a different binary/arguments, review and preserve them explicitly instead of overwriting the service. Back up the current plist. With the daemon booted out, install the wrapper into the protected HomeDir and update only the native core's ProgramArguments to the wrapper:

```sh
sudo install -m 0700 -o root deploy/routes/mihomo-start-macos.sh "$HOME_DIR/mihomo-start-routes"
sudo plutil -replace ProgramArguments -json '["/Library/Application Support/mihomo/mihomo-start-routes"]' /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo install -m 0644 -o root deploy/routes/com.mihomo.route-overrides.plist /Library/LaunchDaemons/
sudo plutil -lint /Library/LaunchDaemons/com.mihomo.daemon.plist /Library/LaunchDaemons/com.mihomo.route-overrides.plist
# After successful config validation and installation:
sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.daemon.plist
sudo launchctl bootstrap system /Library/LaunchDaemons/com.mihomo.route-overrides.plist
```

The launchd job watches the local inbox and periodically reconciles, including after wake. It is a short-lived task, not a new listening service.

## Status and rollout limits

Linux and macOS hook definitions are candidate artifacts; actual administrator provisioning, service start/restart, and expiry after suspension must be verified on each target before enabling the feature. Windows needs an equivalent protected WinSW pre-start hook and SYSTEM scheduled task with narrowly scoped owner access; until those are implemented and validated, do **not** enable route-overrides on Windows. OpenWrt/OpenClash is not supported by this provisioner. Ordinary configuration and legacy services are unchanged when this opt-in is absent.

Do not restart a live Native core or activate these hooks solely to test feature availability. Use an isolated loopback fixture first; the CI fixture exercises scoped static/provider selectors and actual data-plane result against local synthetic proxies.
