# OpenClash Gateway Deployment

Gateways retain OpenClash to handle Dnsmasq integration, OpenWrt firewall rules, and LAN MAC/IP bypass while sharing the same `base.yaml` business policy.

## Responsibility Boundary (Important)

- **Managed by `render.py` (`base.yaml` + `gateway.yaml`)**: `proxy-providers`, `proxy-groups`, `rule-providers`, and `rules`.
- **Managed by OpenClash on OpenWrt**: TUN/TProxy, Dnsmasq forwarding, firewall rules, LAN MAC/IP bypass, and the runtime `dns:` block. Do **not** treat the rendered `gateway-*.yaml` as the final runtime YAML—always inspect OpenClash's generated runtime config on the router.

## Deployment & Pre-Flight Checks

1. Upload rendered `dist/gateway-*.yaml` as your OpenClash config source and (optionally) place `BundleMRS.7z` in the OpenClash core directory for offline cold start.
2. Verify on the router with the installed Smart binary:
   `clash_meta -t -f /etc/openclash/config/<your-config>.yaml`
3. Confirm in OpenClash DNS settings that CN/download domains resolve via domestic DNS while overseas/AI domains resolve via proxy DNS (avoiding overseas CDN mismatch).
4. Keep required ASN/MMDB databases intact if `prefer-asn: true` is enabled on Smart groups.
5. If you set `policy-priority` in your private `devices.local.yaml`, verify the actual weight direction via `GET /group/<name>/weights`.
6. Confirm only 5 visible proxy groups appear in Zashboard and manual/reserve providers emit zero background health-check requests.
