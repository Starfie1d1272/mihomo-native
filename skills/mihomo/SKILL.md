---
name: mihomo
description: Deploy, inspect, troubleshoot, and update a native Mihomo or OpenClash setup managed by mihomo-unified-config. Use when checking proxy status, DNS resolution, rule matches, AI egress nodes, hung long connections, slow downloads, or updating local Mihomo configs.
---

# Mihomo Ops & Diagnostics

Operational guide for inspecting, troubleshooting, and maintaining a local Mihomo or OpenClash installation managed by `mihomo-unified-config`.

## Project Resources

- **Repository**: `https://github.com/Starfie1d1272/mihomo-unified-config`
- **Deployment guide**: `https://github.com/Starfie1d1272/mihomo-unified-config/blob/main/AGENTS.md`
- **Routing policy**: `https://github.com/Starfie1d1272/mihomo-unified-config/blob/main/POLICY.md`

When updating configurations, locate the user's existing local checkout of `mihomo-unified-config` and private `devices.local.yaml`—run `render.py` from that checkout rather than from the user's current development workspace. If the project is not installed yet, follow the deployment guide above.

## Operating Principles

- Inspect effective runtime configuration, controller state, and live connections before making changes—not only the source YAML (OpenClash in particular may modify config during startup).
- Distinguish configured group selection (`now`), actual connection chains, and observed public egress; they are related but not interchangeable.
- Carry out explicitly requested changes directly (such as switching a group's node or reloading config). Confirm first if an operation could interrupt an active remote session or affect other devices.
- Keep subscription URLs, tokens, and controller secrets out of logs and reports.
- Verify the result after applying changes.

## Controller API & Diagnostic Workflows

Query the local Mihomo External Controller (`http://127.0.0.1:9090` by default on desktop, or the router's configured OpenClash controller URL; pass `Authorization: Bearer <secret>` if configured):

1. **Service & controller health**:
   - Check the system service (`systemctl status mihomo` on Linux, `launchctl print system/com.mihomo.daemon` on macOS, `mihomo-winsw.exe status` on Windows, or OpenClash status on OpenWrt).
   - Query `GET /version` and `GET /configs` for core version and mode.
2. **Providers, rulesets & proxy groups**:
   - `GET /providers/proxies` and `GET /providers/rules` to verify subscriptions and `.mrs` rulesets loaded cleanly.
   - `GET /rules` to inspect active routing rules.
   - `GET /proxies` (fetch the full JSON and look up group names locally to avoid URL-encoding errors on names containing `/`, spaces, CJK, or emoji such as `ChatGPT/Codex`).
   - **Smart weight & cache inspection** (when running Smart core):
     - `GET /group/weights` and `GET /group/<encoded-name>/weights` return cached node rankings (empty weights mean data has not accumulated yet, not that nodes are down).
     - `DELETE /proxies/<encoded-name>` unpins a manual override on an auto group (`smart` / `url-test`).
     - `POST /cache/smart/flush` (or `POST /cache/smart/flush/<config>`) clears Smart statistics cache when needed.
   - **Delay testing scope** (URL-encode all path segments and pass `url` + `timeout` query parameters):
     - Global proxy or group: `GET /proxies/<encoded-name>/delay?url=...&timeout=5000`
     - Group batch delay: `GET /group/<encoded-name>/delay?url=...&timeout=5000` — **not strictly read-only**: on Smart/URL-Test auto groups it clears manual pinned selections before probing.
     - Individual node inside a Proxy Provider: `GET /providers/proxies/<encoded-provider>/<encoded-node>/healthcheck?url=...&timeout=5000` (provider-backed nodes may return `Resource not found` on `/proxies/<name>/delay`).
   - Switching a `select` or `smart` group uses `PUT /proxies/<urlencoded-group>` with `{"name": "<node>"}` (`PATCH` returns `405`).
3. **Egress, DNS & slow-download checks**:
   - Inspect the full connection chain in `GET /connections` (`rule` and `rulePayload` show why it routed there). For ordinary single-hop proxies, `chains[0]` identifies the dialed leaf node and `chains[-1]` is usually the outermost group (the leaf node name does not guarantee a specific public egress IP). In automatic mode, Smart's `now` reports `"Smart - Select"` (it shows a concrete node name only when manually pinned).
   - Pair `GET /dns/query?name=<domain>&type=A` with `GET /connections`—a single DNS query does not always match the final IP used by an application.
4. **Hung long connections (WebSocket / SSE / gRPC stalls)**:
   - When an existing stream hangs after a node issue or switch, first check whether *new* connections also fail; if new connections succeed and only an older stream is stuck, locate that entry in `GET /connections` and close only its ID via `DELETE /connections/<id>` instead of dropping all connections or restarting the core.
   - On Smart core, distinguish `DELETE /connections/<id>` (plain close/reconnect) from `DELETE /connections/smart/<id>` (marks the node poorly performing/blocked for Smart before closing—use only when intentionally penalizing the current node).
5. **Updating local configuration & core**:
   - In the local `mihomo-unified-config` checkout, pull updates if needed, re-render only the local target (`render.py --devices <private-spec> --target <device>`), validate with the **active target binary** (`mihomo -t -d <HomeDir> -f <config.yaml>`), apply, and reload or restart the service.
   - **Core upgrades**: check `GET /version` and installation source first (see `deploy/core-selection.md`). Never upgrade a Smart core via `channel=release` (which downloads official standard Mihomo and breaks `type: smart` configs), and never use the built-in updater to overwrite package-manager-owned binaries.
   - When shared configuration or rendering logic changed, remind the user to regenerate and apply the configuration on other affected devices.

## Multi-Device Configuration

- Locate the existing private configuration source (e.g. a private Git repo or local directory) and the public `mihomo-unified-config` checkout before syncing or updating; prefer `git pull --ff-only` when pulling.
- Distinguish temporary local switches (`PUT /proxies/...`) from persistent configuration changes in `devices.local.yaml`.
- Account for `profile.store-selected: true` and shared `cache.db`: Mihomo restores cached selections on reload (which can override an updated `default-selected`), and Smart stores its `smart_stats` bucket inside `cache.db` keyed by config filename + group + target + node. Keep deployed config filenames stable (`config.yaml`), apply immediate switches via `PUT /proxies/...` when needed, and **never delete or sync `cache.db` across devices**.
- Render, validate, and apply changes only to the affected targets (for OpenClash gateways, render on the main machine and upload rather than installing Git/Python on the router).
- Report which devices were updated (including public/private commit SHAs when available) and which affected devices still need to apply the changes.

## Practical Pitfalls

- **Do not treat a second Mihomo instance on alternate ports as isolated**: while an existing TUN or system DNS is active, running a parallel Mihomo instance on different ports does not isolate its outbound routing or DNS. Do not interpret nested-instance failures as production node failures without checking the real path.
- **Under TUN, distinguish local TCP acceptance from end-to-end connectivity**: a fast TCP connect (`nc`) or ICMP reply (`ping`) alone does not prove upstream reachability, and Fake-IP DNS answers (`dig`) may not be real destination IPs. Correlate end-to-end application or TLS checks (`curl`, `openssl s_client`) with controller delay tests, DNS results, and live connection chains.
- **Read `testUrl` and matching `extra` history carefully**: historical probe URLs can remain in `extra`. An empty `history` means no recorded samples for the current object (not proof of lifetime failure, and failed tests may still record `0` delay); check timestamps, `alive` state, and measured delays together.
- **Account for Smart active probing & `policy-priority`**: Smart may actively probe real targets and penalize nodes on service-level errors (e.g. HTTP 429/451/Cloudflare challenges), and `policy-priority` can outweigh latency in some selection paths—inspect `/group/weights` and `/connections` rather than guessing from latency alone.
- **Sample thoughtfully and respect metered providers**: avoid blaming a line or local config from a single timeout, do not run indiscriminate active delay tests across pay-as-you-go manual-only providers, and remember `curl` hitting a Cloudflare JS challenge (HTTP 403) does not necessarily mean browser access is broken—though not every 403 is a Cloudflare challenge.
- **Bound streaming endpoints**: endpoints such as `/traffic`, `/memory`, and `/logs` stream indefinitely—always pass a timeout (e.g., `curl --max-time 5 http://127.0.0.1:9090/traffic`).

## Reporting

Report concrete evidence (service status, core version, matched rule, active node/chain, DNS result). Mention Zashboard (`http://127.0.0.1:9090/ui/` on desktop, which natively supports Smart weights, cache flush, and bad-connection marking) when visual switching or live connection inspection is convenient.
