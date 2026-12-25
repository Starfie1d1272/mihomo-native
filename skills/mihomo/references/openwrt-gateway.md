# Native OpenWrt Gateway Routing & DNS

Load this reference for native Mihomo on OpenWrt (`procd` / firewall4), especially transparent routing of LAN clients, TUN startup errors, or mixed client DNS policies.

## 1. Routing Ownership

- Prefer Mihomo's native Linux `auto-route: true` + `auto-redirect: true` for transparent gateways where the running core/kernel supports it. `auto-redirect` configures TCP interception and requires `auto-route`; use device-specific exclusions for local networks, management, VPN/mesh traffic and the core's own upstream path. See the [official TUN documentation](https://wiki.metacubex.one/en/config/inbound/tun/).
- Determine whether the gateway is the main router or a single-arm side router, and whether all LAN clients or a selected subset should be captured. The traffic arriving at a side router depends on the clients' default gateway and DNS settings; it is not equivalent to capturing all traffic at the main router.
- Assign one owner to each interception path, routing table and firewall rule. With a native service, keep firewall4 responsible for ordinary zone policy and forwarding; let Mihomo manage its own auto-routing rules or use a deliberately scoped manual routing integration.

## 2. Verify the Data Path

A running Controller is a control-plane check. For transparent routing, additionally inspect the active TUN address, policy rules and referenced route tables, and nftables hooks/counters. Use the actual device name in place of the example `utun`:

```sh
ip addr show dev utun
ip rule show
ip route show table all
nft list ruleset
logread -e mihomo
```

From a captured LAN client, query DNS and make a real TLS/HTTPS request without setting an explicit proxy. Correlate the connection's rule and egress with the Controller and packet counters. Exercise UDP (for example DNS and a supported QUIC request) separately; test a bypassed client and management/mesh access where applicable. Recheck after network and firewall reloads.

## 3. Auto-Redirect Startup Failures & Manual Routing

The error `Start TUN listening error: auto redirect: conn.Receive: netlink receive: file exists` was reproduced on ImmortalWrt 25.12.2 (OpenWrt derivative) / Linux 6.12.103 / Smart build `daf3ad0`. This identifies an auto-redirect setup failure; it does not establish a kernel-wide incompatibility. The similar [Mihomo #3001](https://github.com/MetaCubeX/mihomo/issues/3001) report was closed as invalid, not confirmed as a root cause.

1. Inspect live processes, nftables and routing state for another proxy manager, overlapping marks/tables, or stale objects owned by this service. Stop the duplicate owner and remove only its identified stale state. Revalidate after a clean start.
2. If auto-redirect still fails on the target combination, use manual policy routing with the core's TUN stack: disable automatic route/redirect generation, assign a dedicated routing mark/table and select only the intended ingress/traffic. Exclude local, management, upstream and overlay routes before capture. Keep TUN address ownership with Mihomo; the interface and its address are both needed, including after OpenWrt network reloads (see [#3408](https://github.com/MetaCubeX/mihomo/issues/3408)).
3. Give the manual nftables integration its own named objects and predictable start, reload and stop lifecycle. Rules included from `/etc/nftables.d/` run inside `table inet fw4` ([firewall4 include layout](https://lxr.openwrt.org/source/firewall4/root/etc/nftables.d/)); avoid flushing other services' rules, and validate the ruleset with `fw4 check`.

**System TCP stack input**: with manual routing and `stack: system` (or the TCP portion of `mixed`), the TUN stack can rewrite packets to a local TCP listener. A restrictive firewall may drop these on the TUN ingress path. If packet capture and input-chain counters show that drop, allow only the actual TUN ingress interface and internal listener endpoint for this path. Discover the addresses and listener port from the running interface/socket state and observed packets; reconcile the rule when they change. Keep normal zone restrictions instead of enabling blanket TUN-zone input acceptance.

Implementation references: [Smart auto-redirect setup](https://github.com/vernesong/mihomo/blob/daf3ad0/listener/sing_tun/server.go#L423-L446), [startup](https://github.com/vernesong/mihomo/blob/daf3ad0/listener/sing_tun/server.go#L515-L527), and its sing-tun v0.4.27 dependency's [TUN addresses](https://github.com/metacubex/sing-tun/blob/v0.4.27/stack_system.go#L85-L97), [TCP listener](https://github.com/metacubex/sing-tun/blob/v0.4.27/stack_system.go#L136-L156) and [packet rewrite](https://github.com/metacubex/sing-tun/blob/v0.4.27/stack_system.go#L414-L451).

## 4. DNS Ownership & Recovery

- Keep a single DNS capture owner. In a dedicated all-LAN takeover, a static LAN DNS redirect to Mihomo can coexist with `dnsmasq` on a separate local port for local names, as in the [deployment example](https://github.com/Starfie1d1272/mihomo-native/blob/main/deploy/openwrt/README.md). Align it with TUN DNS hijack so the same query is not intercepted twice.
- On a main router serving mixed LAN roles or requiring Internet recovery when Mihomo stops, keep `dnsmasq` on port 53 for ordinary DHCP/local DNS and capture only selected clients' queries for Mihomo while its data path is healthy. Verify local DNS and bypassed clients independently.
- Tie conditional interception to actual health: running core, working DNS, TUN address and expected policy route. Recheck on service, network and firewall changes. Remove the interception path before taking its target down; restore it after verification.
- Choose the failure policy according to the deployment goal: **fail-open** restores ordinary direct routing and DNS when proxying fails, prioritizing connectivity but exposing traffic to the direct path; **fail-closed** blocks captured traffic until proxy service returns, prioritizing the intended egress boundary. Test the chosen policy by stopping and restoring the service during an authorized maintenance window.
