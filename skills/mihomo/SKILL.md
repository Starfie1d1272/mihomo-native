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

- Inspect the current service, configuration, and live connections before making changes.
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
   - Switching a `select` group uses `PUT /proxies/<urlencoded-group>` with `{"name": "<node>"}` (`PATCH` returns `405`).
3. **Egress, DNS & slow-download checks**:
   - `GET /connections` shows real-time traffic: `chains[-1]` is the matched group, `chains[0]` is the actual dialed leaf node (essential on OpenClash Smart groups where `now` only reports `"Smart - Select"`), and `rule`/`rulePayload` show why it routed there.
   - Pair `GET /dns/query?name=<domain>&type=A` with `GET /connections`—a single DNS query does not always match the final IP used by an application.
4. **Hung long connections (WebSocket / SSE / gRPC stalls)**:
   - Group failovers only affect *new* connections; existing streams stay on the old node and can hang silently if the path drops packets without RST.
   - Locate the stale connection in `GET /connections` and close only that entry with `DELETE /connections/<id>` rather than dropping all connections.
5. **Updating local configuration**:
   - In the local `mihomo-unified-config` checkout, pull updates if needed, re-render only the local target (`render.py --devices <private-spec> --target <device>`), validate with `mihomo -t -d <HomeDir> -f <config.yaml>`, apply, and reload or restart the service.
   - When shared configuration or rendering logic changed, remind the user to regenerate and apply the configuration on other affected devices.

## Practical Pitfalls

- **Do not trust `ping` / `nc` / `openssl s_client` to real IPs while TUN is active**: `auto-route` intercepts traffic (`0–1 ms` TCP connect only proves TUN accepted the packet) and Fake-IP intercepts `dig`. Rely on Mihomo's delay API (`GET /proxies/<name>/delay?url=...&timeout=5000`), `GET /connections`, and `GET /dns/query`.
- **Check `testUrl` / `history`, not stale `extra` keys**: `GET /proxies` accumulates old probe URLs in `extra`; empty `history` means health checks have never succeeded.
- **Avoid single-sample blame**: distinguish provider/line flaps from local issues across multiple samples, and remember `curl` hitting HTTP 403 Cloudflare JS challenges does not mean browser access is broken.
- **Bound streaming endpoints**: endpoints like `GET /traffic` stream indefinitely—always pass a curl timeout (`-m`) if querying them.

## Reporting

Report concrete evidence (service status, matched rule, active node/chain, DNS result). Mention Zashboard (`http://127.0.0.1:9090/ui/` on desktop) when visual switching or live connection inspection is convenient.
