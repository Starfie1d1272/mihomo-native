# OpenClash Gateway Deployment

Gateways keep OpenClash to manage Dnsmasq integration, OpenWrt firewall rules, and LAN MAC/IP bypass while sharing the same `base.yaml` business policy.

## Requirements

- OpenWrt router running OpenClash with the Smart-capable Mihomo core (`clash_meta`).
- Rendered `dist/gateway-home.yaml` or `dist/gateway-dorm.yaml` from `render.py --target <gateway>`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Responsibility Boundary

- **Managed by `render.py` (`base.yaml` + `gateway.yaml`)**: `proxy-providers`, `proxy-groups`, `rule-providers`, and `rules`.
- **Managed by OpenClash on OpenWrt**: TUN/TProxy, Dnsmasq forwarding, firewall rules, LAN MAC/IP bypass, DHCP Option 6, and the runtime `dns:` block. Do **not** treat the rendered `gateway-*.yaml` as the final runtime YAML—always inspect OpenClash's generated runtime config on the router.

## Install / Migrate

1. Back up your currently working OpenClash config file on the router.
2. Upload rendered `dist/gateway-*.yaml` as your OpenClash config source (and optionally place `BundleMRS.7z` in the OpenClash core directory).
3. Keep existing ASN/MMDB databases intact if `prefer-asn: true` is enabled on Smart groups.

## Validate

On the router, validate against the installed Smart binary **before** switching active traffic:

```sh
clash_meta -t -f /etc/openclash/config/<your-config>.yaml
```

## Start & Verify

1. Select the uploaded config in LuCI → OpenClash and start/apply.
2. Open Zashboard (or OpenClash's dashboard) and confirm:
   - Only **5 visible proxy groups** appear.
   - Manual/reserve-only providers emit zero background health-check traffic.
   - CN/download domains resolve via domestic DNS while overseas/AI domains resolve via proxy DNS.
   - If you configured `policy-priority` in your private `devices.local.yaml`, check actual weights via `GET /group/<name>/weights`.
   - Confirm OpenClash's own Smart overwrite switches (e.g. `auto_smart_switch`, `smart_policy_priority`, `smart_enable_lgbm`) are not overriding the groups rendered by `render.py`—always inspect the generated runtime YAML on the router.
   - LAN devices, NAS/DDNS rules, and DHCP Option 6 bypass clients continue working normally.

## Update

- **Config template updates**: pull the repo, re-run `render.py --target <gateway>`, upload to OpenClash, run `clash_meta -t`, and apply.
- **Core updates**: update the Mihomo Smart core through OpenClash or router packages.

## Stop / Restart & Rollback

Use LuCI → OpenClash (or `/etc/init.d/openclash restart` / `stop`). To roll back, switch OpenClash back to your backed-up config file and restart the service.
