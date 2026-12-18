# OpenWrt Native Gateway Deployment (`kind: gateway-native`)

Run Mihomo directly on OpenWrt 24.10+ (`fw4` / nftables + `procd`) without OpenClash.

## 1. Topology Assumptions & Security Baseline

- **Loopback-only API by default**: `gateway-native.yaml` binds `external-controller` to `127.0.0.1:9090`. Only override it to `0.0.0.0:9090` (or your LAN IP) when a strong `secret` is configured in `config.yaml` — CORS does not replace API authentication.
- **Interface & side-router assumptions**: `50-mihomo-dns.nft` redirects all TCP/UDP `:53` arriving on `br-lan` to `:7874`. Adjust `iifname` to match your LAN bridge and verify ordering if another DNAT rule already intercepts port `53`. For single-arm side-router topologies, keep LAN masquerade enabled in `/etc/config/firewall` and disable ICMP redirects (`99-side-router.conf`).

## 2. First-Time Setup

Back up your existing `/etc/config/dhcp` (and any existing `/etc/nftables.d/` files) before making changes so you can revert manually if you decide not to cut over.

1. **Install binary & HomeDir**:
   - Place the Mihomo binary (`vernesong/mihomo` Smart or official `MetaCubeX/mihomo`) at `/usr/bin/mihomo` (`chmod 0755`).
   - Create `/etc/mihomo/` (`chmod 0700`) containing your rendered `config.yaml` (`chmod 0600`), `ASN.mmdb` (required for `core: smart` with `prefer-asn: true`), and Zashboard `ui/` (`GeoSite.dat` / `GeoIP.dat` are not required because all rules use `.mrs` rule-providers).
   - Validate before touching services or firewall:
     ```sh
     /usr/bin/mihomo -t -d /etc/mihomo -f /etc/mihomo/config.yaml
     ```
2. **Install system files**:
   - Service script: copy `mihomo.init` to `/etc/init.d/mihomo` (`chmod 0755`).
   - Firewall DNS hijack: copy `50-mihomo-dns.nft` to `/etc/nftables.d/50-mihomo-dns.nft` (bare `chain` block inside `table inet fw4`; ensure `/etc/config/firewall` allows `lan` input on ports `53` and `7874`), then verify with `fw4 check`.
   - Side-router sysctl (if applicable): copy `99-side-router.conf` to `/etc/sysctl.d/99-side-router.conf` and run `sysctl -p /etc/sysctl.d/99-side-router.conf`.
3. **Move `dnsmasq` to port `5300` (`.lan` coexistence)**:
   - In `/etc/config/dhcp`, set `port '5300'` (and `dhcp.lan.ignore '1'` when another main router serves DHCP), keeping default `rebind_protection` / `localservice` protections when only loopback Mihomo queries `127.0.0.1:5300`.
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
   To abort a first-time install, stop/disable `/etc/init.d/mihomo`, remove `/etc/nftables.d/50-mihomo-dns.nft`, restore your backed-up `/etc/config/dhcp`, restart `dnsmasq`, and run `fw4 reload`.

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

**Verify live operation** (run on the router; also query the router's LAN IP `:53` from a LAN client to verify the `br-lan` nftables hijack):

```sh
/etc/init.d/mihomo status
nft list chain inet fw4 mihomo_dns_hijack
ip link show utun
nslookup www.google.com 127.0.0.1:7874
curl -fsS -o /dev/null -w "proxy_http=%{http_code}\n" -x 127.0.0.1:7893 https://www.cloudflare.com/robots.txt
```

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
