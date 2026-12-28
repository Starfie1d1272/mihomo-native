# OpenWrt Native Gateway Deployment (`kind: gateway-native`)

Optional [Running History](../running-history.md) uses its own Recorder service. Enable or update it independently; no Mihomo, OpenClash, or firewall changes are needed.

Run Mihomo directly on OpenWrt 24.10+ (`fw4` / nftables + `procd`) without OpenClash.

## 1. Topology Assumptions & Security Baseline

- **Loopback-only API by default**: `gateway-native.yaml` binds `external-controller` to `127.0.0.1:9090`. Only override it to `0.0.0.0:9090` (or your LAN IP) when a strong `secret` is configured in `config.yaml` — CORS does not replace API authentication.
- **Multi-backend Zashboard**: a dashboard served by a desktop's local controller has an origin such as `http://127.0.0.1:9090`, even when it connects to a gateway's LAN API. The gateway profile already allows the two default desktop origins; if you override `external-controller-cors.allow-origins` in a device specification, the entire list is replaced. Retain the exact origins of the dashboards you use (scheme, hostname and port, without a path); see [the device example](../../devices.example.yaml). Keep controller authentication and LAN firewall restrictions. Enable `allow-private-network` only for a deployment that requires browser private-network access, alongside a specific origin allowlist. See [Mihomo external controller documentation](https://wiki.metacubex.one/en/config/general/#external-control-api).
- **All-LAN DNS & side-router assumptions**: `50-mihomo-dns.nft` redirects all TCP/UDP `:53` arriving on `br-lan` to `:7874`. Adjust `iifname` to match your LAN bridge and verify ordering if another DNAT rule already intercepts port `53`. This static redirect is intended for a dedicated all-LAN DNS takeover. For main routers with mixed client roles or DNS recovery requirements, keep `dnsmasq` on port 53 and capture only the intended clients while Mihomo is healthy; see [OpenWrt gateway routing and DNS](../../skills/mihomo/references/openwrt-gateway.md). For single-arm side-router topologies, keep LAN masquerade enabled in `/etc/config/firewall` and disable ICMP redirects (`99-side-router.conf`).

## 2. First-Time Setup

The following commands implement the all-LAN DNS takeover example. Back up your existing `/etc/config/dhcp` (and any existing `/etc/nftables.d/` files) before making changes so you can revert manually if you decide not to cut over.

1. **Install binary & HomeDir**:
   - Place the Mihomo binary (`vernesong/mihomo` Smart or official `MetaCubeX/mihomo`) at `/usr/bin/mihomo` (`chmod 0755`).
   - Create `/etc/mihomo/` (`chmod 0700`) containing your rendered `config.yaml` (`chmod 0600`), `ASN.mmdb` (required for `core: smart` with `prefer-asn: true`), and Zashboard `ui/` (`GeoSite.dat` / `GeoIP.dat` are not required because all rules use `.mrs` rule-providers).
   - Validate before touching services or firewall:
     ```sh
     /usr/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml
     ```
2. **Install system files**:
   - Service script: copy `mihomo.init` to `/etc/init.d/mihomo` (`chmod 0755`).
   - All-LAN DNS hijack: copy `50-mihomo-dns.nft` to `/etc/nftables.d/50-mihomo-dns.nft` (bare `chain` block inside `table inet fw4`; ensure `/etc/config/firewall` allows `lan` input on ports `53` and `7874`), then verify with `fw4 check`.
   - Side-router sysctl (if applicable): copy `99-side-router.conf` to `/etc/sysctl.d/99-side-router.conf` and run `sysctl -p /etc/sysctl.d/99-side-router.conf`.
3. **Move `dnsmasq` to port `5300` for the all-LAN takeover example (`.lan` coexistence)**:
   - For this topology, in `/etc/config/dhcp`, set `port '5300'` (and `dhcp.lan.ignore '1'` when another main router serves DHCP), keeping default `rebind_protection` / `localservice` protections when only loopback Mihomo queries `127.0.0.1:5300`.
   - Forward `+.lan` in your device spec:
     ```yaml
     dns:
       nameserver-policy:
         "+.lan":
           - 127.0.0.1:5300
     ```
4. **Enable & start**:
   ```sh
   set -e
   /usr/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml
   fw4 check
   /etc/init.d/dnsmasq restart
   /etc/init.d/mihomo enable
   /etc/init.d/mihomo start
   fw4 reload
   ```
   To abort a first-time install, remove `/etc/nftables.d/50-mihomo-dns.nft` and reload `fw4` before stopping/disabling `/etc/init.d/mihomo`. Restore your backed-up `/etc/config/dhcp` and restart `dnsmasq`.

## 3. Routine Config Update & Rollback

For day-to-day updates of `config.yaml` (without modifying `dnsmasq`, `fw4`, or the binary; if you also upgrade `/usr/bin/mihomo` or `/etc/init.d/mihomo`, back up and restore those files alongside `config.yaml`):

```sh
set -e

# Stage the new config as /etc/mihomo/config.yaml.new and validate before swapping
/usr/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml.new
cp -p /etc/mihomo/config.yaml /etc/mihomo/config.yaml.prev
mv /etc/mihomo/config.yaml.new /etc/mihomo/config.yaml
chmod 0600 /etc/mihomo/config.yaml
/etc/init.d/mihomo restart
```

**Verify live operation** (run on the router for this example):

```sh
/etc/init.d/mihomo status
nft list chain inet fw4 mihomo_dns_hijack
ip addr show dev utun
ip rule show
ip route show table all
nslookup www.google.com 127.0.0.1:7874
curl -fsS -o /dev/null -w "proxy_http=%{http_code}\n" -x 127.0.0.1:7893 https://www.cloudflare.com/robots.txt
```

From a LAN client intended to be transparently routed, query the router's LAN IP on port 53 and make an HTTPS request without an explicit proxy. Confirm the expected route, rule and egress in the Controller; verify UDP as well when required. A successful router-local explicit-proxy request alone does not exercise the LAN forwarding path.

For multi-backend dashboard access, also verify from the dashboard host using its actual browser origin and the controller's LAN address (replace the example addresses):

```sh
curl --noproxy '*' -i -X OPTIONS http://192.168.50.1:9090/version \
  -H 'Origin: http://127.0.0.1:9090' \
  -H 'Access-Control-Request-Method: GET' \
  -H 'Access-Control-Request-Headers: authorization'
```

Check that `Access-Control-Allow-Origin` matches the requested origin and the authorization header is allowed; then connect from the actual dashboard using the controller secret. A successful HTTP status alone does not establish CORS permission.

**Idempotent rollback** (safe to run more than once; restores only `config.yaml` and leaves `dnsmasq`/`fw4` untouched):

```sh
set -e
[ -f /etc/mihomo/config.yaml.prev ]
cp -p /etc/mihomo/config.yaml.prev /etc/mihomo/config.yaml
/etc/init.d/mihomo restart
```

## 4. OpenWrt `sysupgrade` Persistence

Add these paths to `/etc/sysupgrade.conf` so firmware upgrades preserve the native Mihomo installation:

```text
/usr/bin/mihomo
/etc/mihomo/
/etc/init.d/mihomo
/etc/nftables.d/50-mihomo-dns.nft
/etc/sysctl.d/99-side-router.conf
```
