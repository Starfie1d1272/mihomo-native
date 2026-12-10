# OpenClash Gateway Deployment

Gateways keep OpenClash to manage Dnsmasq integration, OpenWrt firewall rules, and LAN MAC/IP bypass while sharing the same `base.yaml` business policy.

## Requirements

- OpenWrt router running OpenClash with a Mihomo core (`clash_meta`) matching your target's `core` setting (**Smart** by default for gateways, or official **Standard** if `core: standard` is set—see [`../core-selection.md`](../core-selection.md)).
- Rendered `dist/gateway-home.yaml` or `dist/gateway-dorm.yaml` from `render.py --devices <private-spec> --target <gateway>`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Responsibility Boundary

- **Managed by `render.py` (`base.yaml` + `gateway.yaml`)**: `proxy-providers`, `proxy-groups`, `rule-providers`, and `rules`.
- **Managed by OpenClash on OpenWrt**: TUN/TProxy, Dnsmasq forwarding, firewall rules, LAN MAC/IP bypass, DHCP Option 6, and the runtime `dns:` block. Do **not** treat the rendered `gateway-*.yaml` as the final runtime YAML—always inspect OpenClash's generated runtime config on the router.

## Install / Migrate

1. Back up your currently working OpenClash config file on the router.
2. Upload rendered `dist/gateway-*.yaml` as your OpenClash config source (and optionally place `BundleMRS.7z` in the OpenClash core directory).
3. Keep existing `ASN.mmdb` intact when running `core: smart` with `prefer-asn: true`.

## Validate

On the router, validate against the active OpenClash core binary and real HomeDir **before** switching active traffic (adjust binary/HomeDir path to match your router):

```sh
/etc/openclash/core/clash_meta -t -d /etc/openclash -f /etc/openclash/config/<your-config>.yaml
```

## Start & Verify

1. Select the uploaded config in LuCI → OpenClash and start/apply.
2. Open Zashboard (or OpenClash's dashboard) and confirm:
   - Only **5 visible proxy groups** appear.
   - Manual/reserve-only providers emit zero background health-check traffic.
   - CN/download domains resolve via domestic DNS while overseas/AI domains resolve via proxy DNS.
   - Under both `core: smart` and `core: standard`, inspect OpenClash's generated runtime YAML on the router to confirm plugin Smart overwrite switches (e.g. `auto_smart_switch`, `smart_policy_priority`, `smart_enable_lgbm`) are not overriding or silently converting the groups rendered by `render.py` (and check `GET /group/<name>/weights` if using Smart `policy-priority`).
   - LAN devices, NAS/DDNS rules, and DHCP Option 6 bypass clients continue working normally.

## Update

- **Config template updates**: pull the repo, re-run `render.py --devices <private-spec> --target <gateway>`, upload to OpenClash, run `clash_meta -t -d /etc/openclash -f ...`, and apply.
- **Core updates**: update the Mihomo core through OpenClash or router packages while keeping it aligned with your device's `core` setting (`smart` vs. `standard`).

## Stop / Restart & Rollback

Use LuCI → OpenClash (or `/etc/init.d/openclash restart` / `stop`). To roll back, switch OpenClash back to your backed-up config file and restart the service.
