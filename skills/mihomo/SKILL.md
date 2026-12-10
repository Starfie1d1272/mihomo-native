---
name: mihomo
description: Deploy, inspect, troubleshoot, and update a native Mihomo or OpenClash setup managed by mihomo-unified-config. Use when checking proxy status, DNS resolution, rule matches, AI egress nodes, slow downloads, or updating local Mihomo configs.
---

# Mihomo Ops & Diagnostics

Lightweight operational guide for managing a local Mihomo installation configured via `mihomo-unified-config`.

## Sources of Truth

- **Initial deployment & migration**: follow `AGENTS.md` and `deploy/<platform>/README.md` in this repository.
- **Routing & group contracts**: see `POLICY.md`.
- **Runtime API**: query the local Mihomo External Controller (`http://127.0.0.1:9090` by default on desktop, or the router's configured OpenClash controller URL; include `Authorization: Bearer <secret>` if a secret is set).

## Safety Rules

- **Read-only by default**: status checks, group/node inspection, DNS queries, connection logs, and rule checks are safe to run immediately.
- **Confirm before mutating**: ask the user before switching selected nodes, changing proxy mode, modifying config files, or restarting/stopping the service.
- **Never expose secrets**: never print subscription URLs, tokens, or controller secrets in command output summaries or final responses.

## Common Operational Tasks

1. **Service & controller health**:
   - Check the system service (`systemctl status mihomo` on Linux, `launchctl print system/com.mihomo.daemon` on macOS, `mihomo-winsw.exe status` on Windows, or OpenClash status on OpenWrt).
   - Probe controller version and mode via `GET /version` and `GET /configs`.
2. **Check AI or service egress**:
   - Query `GET /proxies` (or `GET /proxies/<group>`) to inspect the currently selected node (`now`) for `Claude`, `Google`, `ChatGPT/Codex`, `AI普通服务`, `国外流量`, or fixed-egress groups.
   - Inspect active connections via `GET /connections` (`rule`, `rulePayload`, and `chains` show which rule matched and which final node was dialed).
3. **Diagnose slow downloads or wrong routing (e.g., Steam, NVIDIA, GitHub)**:
   - Query `GET /dns/query?name=<domain>&type=A` to verify which IP/CDN the domain resolves to.
   - Check `GET /connections` for the target host to see whether it hit `DIRECT`, a CN download ruleset, or `MATCH,国外流量`.
4. **Update local configuration**:
   - Pull latest `mihomo-unified-config`, re-render only the local target (`render.py --devices <private-spec> --target <device>`), validate with `mihomo -t -d <HomeDir> -f <config.yaml>`, apply atomically, and reload or restart the service.
   - When shared configuration or rendering logic changed, remind the user to regenerate and apply the configuration on other affected devices.

## Reporting

Report concrete evidence (service status, matched rule, active node/chain, DNS result) rather than guesses. Point desktop users to Zashboard (`http://127.0.0.1:9090/ui/`) when visual inspection or manual node switching is more convenient.
