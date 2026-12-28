# OpenClash Gateway Deployment

Optional [Running History](../running-history.md) uses its own Recorder service. Enable or update it independently; no Mihomo, OpenClash, or firewall changes are needed.

Gateways keep OpenClash to manage Dnsmasq integration, OpenWrt firewall rules, and LAN MAC/IP bypass while sharing the same `base.yaml` business policy.

## Requirements

- OpenWrt router running OpenClash with a Mihomo core (`clash_meta`) matching your target's `core` setting (**Standard** for `core: standard` or **Smart** for `core: smart`—see [`../core-selection.md`](../core-selection.md)).
- Rendered `dist/gateway-home.yaml` or `dist/gateway-dorm.yaml` from `render.py --devices <private-spec> --target <gateway>`.
- Optional for offline cold start: `BundleMRS.7z` from [MetaCubeX/meta-rules-dat releases](https://github.com/MetaCubeX/meta-rules-dat/releases).

## Responsibility Boundary

- **Managed by `render.py` (`base.yaml` + `gateway.yaml`)**: `proxy-providers`, `proxy-groups`, `rule-providers`, and `rules`.
- **Managed by OpenClash on OpenWrt**: TUN/TProxy, Dnsmasq forwarding, firewall rules, LAN MAC/IP bypass, DHCP Option 6, and the runtime `dns:` block. Do **not** treat the rendered `gateway-*.yaml` as the final runtime YAML—always inspect OpenClash's generated runtime config on the router.

## Install / Migrate

1. Back up your currently working OpenClash config file on the router.
2. Upload rendered `dist/gateway-*.yaml` as your OpenClash config source (and optionally place `BundleMRS.7z` in the OpenClash core directory). On minimal routers without `sftp-server`, transfer over SSH directly (`ssh root@<router> 'cat > /etc/openclash/config/<name>.yaml' < dist/<name>.yaml`).
3. Keep existing `ASN.mmdb` intact when running `core: smart` with `prefer-asn: true`.

## Validate

On the router, validate against the active OpenClash core binary and real HomeDir **before** switching active traffic (adjust binary/HomeDir path to match your router):

```sh
/etc/openclash/core/clash_meta -t -d /etc/openclash -f /etc/openclash/config/<your-config>.yaml
```

## OpenClash Operational Notes

- **Runtime path rewrites & injection**: OpenClash typically rewrites source provider paths to `./proxy_provider/` and `./rule_provider/<name>` and may inject extra rulesets (such as `oc-cn-domain`) and DNS fields—always inspect the router's actual generated runtime YAML rather than only the uploaded source file.
- **Node-domain DNS (`proxy-server-nameserver`)**: Ordinary direct node dialing (without `dialer-proxy`) uses `proxy-server-nameserver` (`respect-rules` does not apply), so adding `DOMAIN-SUFFIX DIRECT` routing rules does not fix node-dial DNS failures. If node dialing fails with `couldn't find ip`, test each configured resolver for valid A/AAAA records (ruling out CNAME-only responses) and configure verified resolvers via OpenClash's native Node Domain Resolve (`node_resolve`) setting while confirming the generated runtime YAML leaves ordinary DNS policies intact.
- **Low-resource routers & backups**: Before migrating small-flash or low-RAM routers, check `df -h /overlay` and `MemAvailable`. Store full historical backups in a restricted directory on the management machine (keeping only active rollback essentials on the router), and never delete `ASN.mmdb` or GeoData files still referenced by OpenClash or active configs.
- **Avoiding management-host interference**: A desktop management machine often runs its own Mihomo TUN or sits in the router's LAN bypass list. Use the router's explicit proxy port (`-x http://<router>:7890`) to verify core/policy routing, and use a non-bypassed LAN client to verify transparent proxy (TUN/TProxy + Dnsmasq) behavior rather than testing from the management machine's default route.

## Start & Verify

1. Select the uploaded config in LuCI → OpenClash and start/apply.
2. Open Zashboard (or OpenClash's dashboard) and confirm:
   - Your configured visible proxy groups appear cleanly (without exposing hidden region/fallback groups).
   - Manual/reserve-only providers emit zero background health-check traffic.
   - CN/download domains resolve via domestic DNS while overseas/AI domains resolve via proxy DNS.
   - Under both `core: smart` and `core: standard`, inspect OpenClash's generated runtime YAML on the router to confirm plugin Smart overwrite switches (e.g. `auto_smart_switch`, `smart_policy_priority`, `smart_enable_lgbm`) are not overriding or silently converting the groups rendered by `render.py` (and check `GET /group/<name>/weights` if using Smart `policy-priority`).
   - LAN devices, NAS/DDNS rules, and DHCP Option 6 bypass clients continue working normally.

## Update

- **Config template updates**: pull the repo, re-run `render.py --devices <private-spec> --target <gateway>`, upload to OpenClash, run `clash_meta -t -d /etc/openclash -f ...`, and apply.
- **Core updates**: update the Mihomo core through OpenClash or router packages while keeping it aligned with your device's `core` setting (`smart` vs. `standard`).

## Stop / Restart & Rollback

Use LuCI → OpenClash (or `/etc/init.d/openclash restart` / `stop`). To roll back, switch OpenClash back to your backed-up config file and restart the service.
