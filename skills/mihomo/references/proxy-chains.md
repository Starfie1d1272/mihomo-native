# Proxy Chains, Restricted Networks & Headless Server

Load this reference on demand when configuring `dialer-proxy` relay chains, restricted-network DNS/egress fallbacks, headless Linux relays, or local egress auto-switching. Skip it for ordinary desktop or gateway operations.

## 1. Switchable Provider Relay Chains (`dialer-proxy`)

When local networks block airport entry IPs (e.g. restricted Wi-Fi or regional blocks) while a relay VPS is reachable, chain the whole provider through a visible `select` group so the client keeps full local rules, AI routing, and Zashboard node selection:

```yaml
devices:
  macos:
    # 1. Inject the relay node on this device only
    proxies:
      - name: srv-relay
        type: vmess
        server: <relay-host>
        port: 443
        uuid: <uuid>
        alterId: 0
        cipher: auto
        tls: true
        network: ws
        ws-opts: { path: <ws-path>, headers: { Host: <relay-host> } }

    # 2. Expose a visible `select` group for one-click Direct <-> Relay switching
    extra-proxy-groups:
      - name: 出口链路
        type: select
        proxies: [DIRECT, srv-relay]

    # 3. Override only this device's provider: separate subscription fetch from node dialing
    proxy-providers:
      provider-a:
        proxy: srv-relay               # optional: keep subscription refreshes working if sub host is blocked
        override:
          dialer-proxy: 出口链路        # `dialer-proxy` accepts a `select` group, not only a literal node name
```

- **Why a `select` group (not `fallback`/`url-test`)**: keeps manual control predictable in Zashboard without background probes fighting user selections. Verify the `DIRECT` branch with a live connection on your target Mihomo version (`-t` alone does not verify `dialer-proxy: DIRECT` runtime behavior).
- **DNS behavior under chaining**: when dialing through a relay, node entry hostnames resolve on the relay side; the client only resolves the relay host.
- **Transport hygiene**: prefer formal TLS on a dedicated endpoint for permanent public relays; avoid plaintext HTTP WebSocket in new setups.

## 2. Restricted Networks & Bypass-Self Egress Probing

Run an unprivileged capability preflight (`nc` / `dig`) before changing configs on restricted networks: UDP 53, DoH 443 (`223.5.5.5:443` / `1.12.12.12:443`), SSH/relay ports, and direct TCP to 2–3 provider node `server:port`s.

- **Blocked DoH 443**: if domestic DoH endpoints time out on TCP 443, override `dns.direct-nameserver`, `dns.proxy-server-nameserver`, **and** the CN entries in `dns.nameserver-policy` (`rule-set:google-cn` and `rule-set:cn-domain,...`, since `client.yaml`'s YAML anchor expands at load time) to domestic UDP 53 (e.g. `223.5.5.5`, `119.29.29.29`) while keeping overseas DoH routed through proxy groups.
- **Bypass your own TUN when probing direct reachability**: under an active TUN, plain `socket.connect()` is hijacked by Mihomo (false positive) and system DNS returns Fake-IP. Bind probe sockets to the physical interface (`setsockopt(IPPROTO_IP, IP_BOUND_IF=25, ifindex)` on macOS; `IP_UNICAST_IF` on Windows) and resolve node hostnames via an explicit external UDP resolver (e.g. `dig @223.5.5.5`).
- **Probe real node entries, not Google**: never use `DIRECT -> google/generate_204` to decide Direct vs. Relay—it always fails on mainland CN networks (false relay) and can succeed on networks where Google is open while the airport is blocked (missed relay). Probe direct TCP to 2–3 real provider `server:port` entries instead.
- **Manual-first auto-switch ownership**: if automating `出口链路` switches, apply debounce + cooldown (e.g. 2 consecutive failures to switch to relay, 1 success to return, 45s cooldown) and persist `last_auto` in a small state file—if Controller `now != last_auto`, treat it as a manual user override and log without intervening.

## 3. Headless Linux Server / Relay Pattern

Existing `render.py` expresses headless servers cleanly via `kind: client` + `core: standard` + device-level overrides (no separate template required):

| Field | Headless Override | Why |
| --- | --- | --- |
| `tun` | `{ enable: false }` | Never hijack host routing on a server/VPS |
| `dns` | `enhanced-mode: redir-host`, domestic UDP resolvers, `respect-rules: false` | Avoid Fake-IP and host DNS takeover |
| `external-ui` / `external-ui-url` | `""` / `""` | Disable UI downloads on headless hosts |
| `port` / `socks-port` / `external-controller` | `7890` / `7891` / `127.0.0.1:9090` (loopback) | Mihomo opens no proxy port unless declared |
| `listeners` | Passthrough `vmess+ws`, `mixed`, etc. | Preserve inbound relays or LAN/mesh exits |
| Pinned single-node exit | Hidden `select` in `extra-proxy-groups` with `use` + `filter` | Stable across subscription prefix/domain rotation; bind `listener.proxy` to that group |

## 4. Cold Start & Ruleset/Provider Cache Boundaries

- **Ruleset cache path & format**: HTTP `rule-providers` without an explicit `path:` cache at `<HomeDir>/rules/<md5(url)>` (no extension). `.mrs` files are zstd frames (magic bytes `28 b5 2f fd`)—when pre-seeding via CDN mirrors (e.g. jsDelivr), verify zstd magic and non-trivial size so HTTP/CDN error text is never cached as a silent empty ruleset.
- **`mihomo -t` blind spots**: `-t` validates syntax only; it does not fetch rulesets or catch empty providers. Verify live `GET /providers/rules` (`ruleCount > 0` for every ruleset) and `GET /providers/proxies` (expected node count), plus actual `curl` checks.
- **Cold-start provider `EOF`**: on some networks or releases, the initial HTTP provider pull at startup can fail with `EOF` even when `PUT /providers/proxies/<name>` succeeds immediately afterward. Pre-seed `<HomeDir>/providers/<name>.yaml` before first start so cold boot and reboots recover independently.
- **Restricted-server updates**: if a server cannot reach `raw.githubusercontent.com`, override `rule-providers` at the device level to fetch via a working group (`proxy: ai-fixed-jp`) or a reachable mirror `url:` (note that changing `url:` changes the `rules/<md5(url)>` cache filename, so pre-seeded files must be hashed from the active URL), then verify recovery across a full service restart:
  ```yaml
  devices:
    server:
      rule-providers:
        cn-domain:
          proxy: ai-fixed-jp   # or override `url:` to a reachable mirror
  ```
