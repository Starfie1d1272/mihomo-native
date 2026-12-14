# Mihomo Routing Evaluation & Node Quality Assessment

Load this reference on demand when performing global routing audits, node re-allocation, or node/IP quality checks. Skip it for routine node switches, DNS checks, or single-connection troubleshooting.

## 1. Routing & Architecture Evaluation Guardrails

- **Start with one full snapshot**: Run `python3 scripts/snapshot.py --include-nodes --include-rules --out "${TMPDIR:-/tmp}/snapshot.json"` (using the platform's private temp dir, e.g. `$env:TEMP\snapshot.json` on Windows PowerShell) from the Skill root directory to capture group membership, provider node ownership (with passive cached delays and timestamps), listeners, and ordered rules in one read-only call, and reuse that file instead of re-querying the same endpoints. Never run unsolicited healthchecks across metered `manual` or `reserve` providers.
- **Full configuration reassessment & honesty**: Compare the active configuration, private personal baseline, actual node inventory, billing roles, and user goals. Reuse the recommendation-first workflow in `AGENTS.md` and `deploy/core-selection.md`. If the current design is already sound and well-aligned, state that directly rather than inventing minor nitpicks to look thorough. Recommend changes with evidence; apply them only when requested.
- **When to recommend vs. execute active probing**: Default to a read-only assessment first. Recommend active node/IP probing only when existing evidence is insufficient and measured quality would materially change routing choices—briefly stating scope, estimated time, and minor traffic cost. Scope follows the decision (e.g., current exit, specific AI candidates, or a new provider—not blindly all nodes), and **honor the agreed scope** (user approval for a small representative probe does not authorize expanding to all nodes). When the user has already explicitly requested probing and an idle verified diagnostic exit exists, proceed directly without re-asking implementation details; ask for confirmation only when new side effects are required (such as editing config or restarting Mihomo).
- **Respect user design intent**:
  - Exposing `manual` / `reserve` pools in a `select` group provides intentional user optionality and human-takeover redundancy (balancing metered cost against automatic failover)—their presence as selectable candidates does not by itself generate auto-probes or traffic. Check actual selection and group references rather than treating optionality as a leak or architectural flaw.
  - A `fixed-egress` listener bound to a `select` group gives the user an independent, user-controlled exit (as opposed to an unchangeable hardcoded node). Do not recommend removing selectable groups unless the user asks to lock them down or reports real misclicks/billing leakage.
- **Interpret Smart weights accurately**:
  - `/group/weights` reflects Smart's current selection preference—**not** verified traffic percentage or byte share.
  - Low or zero weight does not mean a node has zero fallback value, and a single failed check does not prove long-term outage.
- **Traffic-based `MATCH` tuning & narrow `extra-rules`**: When traffic sampling shows bulk download CDNs or personal endpoints dominating `MATCH`, keep public `base.yaml` neutral and add **narrow subdomain rules** (e.g. `DOMAIN-SUFFIX,<cdn-subdomain>,DIRECT` rather than the apex domain) in private `devices.local.yaml` (`extra-rules`, shared top-level or per-device). With `respect-rules: true` and `direct-nameserver-follow-policy: true`, adding a `DIRECT` rule normally aligns DNS automatically; add an explicit `dns.nameserver-policy` entry only when pre-rule GeoDNS or pure-IP fallback still leaks.
- **AI region default & on-demand verification**: For AI routing, default to non-HK regions (such as JP, SG, US, or TW) as a low-friction preference so users avoid split web-vs-API regional restrictions—this is a convenience default, **not** a vendor region-eligibility verdict and **not** a reason to strip HK from general-purpose or Google pools. Do **not** proactively fetch vendor policy pages during routine audits. Only verify official region eligibility when the user specifically wants to use a borderline region (such as HK for a supported web app) or hits a real region block—and remember that consumer web apps, developer APIs, and coding agents from the same vendor can differ, and node labels do not prove real exit geography:
  - OpenAI (ChatGPT & API): `https://help.openai.com/en/articles/7947663-chatgpt-and-openai-api-supported-countries-and-territories`
  - Anthropic (Claude, Claude Code & API): `https://www.anthropic.com/legal/supported-regions`
  - Google (Gemini web / Antigravity / Gemini API): `https://support.google.com/gemini/answer/13575153`, `https://antigravity.google/docs/faq/`, `https://ai.google.dev/gemini-api/docs/available-regions`

## 2. Two-Stage Node & IP Quality Methodology

Never switch the user's daily main proxy groups (`国外流量`, `全网优选`, `PROXY`, `GLOBAL`) during batch checks, and never write ad-hoc scripts that slice JSON responses or skip state restoration. Use `scripts/probe.py` (resolved relative to the Skill root) in two decoupled stages:

### Stage 1: Identify Public Exit IPs Over an Isolated Channel

- **Physical prerequisite**: Batch node switching requires a **verified isolated `Selector` group paired with its own loopback HTTP `listener` port** in the active Mihomo config (`probe.py egress` verifies `Selector` type, loopback HTTP host, `listener.port <-> listener.proxy` binding, and a restorable `now` selection before switching; it also excludes nested groups, disables redirects on explicit proxy requests, and performs best-effort restore + state verification on exit). Confirm that `--config` points to the **currently running** config and that the test group is idle (not carrying active user traffic). Reuse an existing verified isolated exit when available—do not edit config or restart Mihomo for a simple check. If none exists, use `probe.py egress --current-only` or stop and ask the user.
- **Optional reusable diagnostic exit (`mihomo-native`)**: When a user opts into deep node/IP evaluation (do not add this by default to every device), define a zero-traffic, hidden diagnostic channel at the **device level** in `devices.local.yaml`, merging with any existing `extra-proxy-groups` and `listeners` on that device (avoid wiping other devices' `extra-proxy-groups` with a blind `[]`):
  ```yaml
  devices:
    macos:
      # Merge into existing extra-proxy-groups / listeners on this device
      extra-proxy-groups:
        - name: 诊断出口
          type: select
          hidden: true
          proxies: [REJECT]       # idle default fails closed; zero business rules or auto probes
          use: [provider-a, provider-b]
      listeners:
        - name: diag-exit
          type: mixed
          port: 20099             # pick any unused loopback port
          listen: 127.0.0.1
          proxy: 诊断出口
  ```
  During initial deployment, if a verified isolated exit already exists you may probe before cutover; otherwise deploy the base configuration with this optional exit, verify live operation, then run Stage 1/Stage 2 and refine selections.
- **Representative preflight & resumable expansion**: Pick 2–3 representative nodes across the relevant providers/regions (`--nodes` or `--limit 3`) for preflight first, saving full JSON to a private temp file on the current platform (e.g. `${TMPDIR:-/tmp}/egress.json` on POSIX or `$env:TEMP\egress.json` on Windows PowerShell):
  ```bash
  python3 scripts/probe.py egress \
    --group "<isolated-group>" \
    --proxy "http://127.0.0.1:<port>" \
    --nodes "<node-a>,<node-b>,<node-c>" \
    --out "${TMPDIR:-/tmp}/egress.json"
  ```
  If preflight succeeds, expand the same run with `--resume --out "${TMPDIR:-/tmp}/egress.json"`, removing **only** the preflight sample cap (`--limit` / sample `--nodes`) while preserving any user-agreed scope (`--match` or explicit `--nodes`) so preflight results are reused without exceeding the authorized scope. For larger target sets, run Stage 1 in a long-running or background command: `probe.py egress` writes an initial checkpoint (preserving the pre-probe `original_node`) before the first switch and atomically updates `--out` every 5 nodes and on exit/signal; use `--retry-failed --out "${TMPDIR:-/tmp}/egress.json"` to merge retried failures into the same `unique_ips` set before Stage 2 (do not reuse a checkpoint file across different devices or concurrent runs).
- A failed or timed-out check on one IP-echo URL only proves that request failed (`ok: false`)—never label the node permanently dead. If you switch to an alternate IP-echo URL for retries, preflight on 2–3 nodes first, prefer HTTPS (treat plaintext HTTP as lower-confidence), and write to a separate `--out` file so observations from different echo endpoints stay distinct (`--retry-failed` enforces matching URLs).

### Stage 2: Deduplicate Public IPs & Query Intelligence APIs Separately

- Once Stage 1 restores and verifies the isolated group, multiple nodes sharing the same public exit IP are deduplicated in `unique_ips`.
- Query candidate IP intelligence APIs by public IP without holding any node switch open (by default uses the system network path; pass `--proxy` only if you want a specific stable exit):
  ```bash
  python3 scripts/probe.py query \
    --from-egress "${TMPDIR:-/tmp}/egress.json" \
    --endpoint ipquery="https://api.ipquery.io/{ip}" \
    --endpoint ipnet="https://ipnet.coffee/api/v1/ip/{ip}" \
    --limit 3 \
    --out "${TMPDIR:-/tmp}/ip_intel.json"
  ```
- Preflight before scaling: Check coverage on 2–3 representative IPs first (reuse or re-include them in the final run without adding custom caching). Drop endpoints that return 403/Cloudflare challenges, 429, or TLS errors rather than hammering them or trying to bypass rate limits.
- Clean up temporary JSON files after reporting.

## 3. Evidence & Scoring Discipline

- **Exit IP is conditioned on `(node, target domain, protocol, time)`**: Providers may route specific AI or streaming domains through cleaner unlock exits than generic IP-echo endpoints, and egress can vary between HTTP and HTTPS or over time. Prefer target-domain evidence over generic echo IPs when evaluating AI/service access, and distinguish an observed egress difference from proven provider-side split routing unless both checks ran on the same pinned node/chain (verified via `/connections`).
- **Generic IP reputation != general transport quality**: High risk scores on generic IP-echo endpoints do not measure latency, throughput, or general web/video stability—do not recommend removing nodes from Smart or general-purpose auto pools solely because of generic IP reputation.
- **Same exit IP != same transport path**: Multiple nodes resolving to the same public exit IP (or `/24` subnet) can still have distinct entry points, transit routes, congestion profiles, and failure domains. Never recommend deleting or hiding routes solely for exit-IP deduplication, and do not equate `/24` concentration with a single shared failure domain.
- **Distinguish flat-rate vs. metered billing**: Remaining quota percentage is not marginal cost. Never recommend shifting bulk traffic onto pay-as-you-go / metered plans just because their remaining balance percentage is high.
- **Separate statistical units & true score coverage**: Report reachability/availability per **node**, and IP risk/reputation per **unique public IP**. Distinguish HTTP/JSON responses (`json_ok`) from IPs that actually contain valid score fields (a valid JSON error payload such as `rate_limit_exceeded` is not a scored IP), and never extrapolate unqueried IPs into reported coverage.
- **ASN / Hosting != Abuse**: Datacenter IPs (such as AWS) are not automatically low quality. Different databases measure different risk attributes and are not official platform risk-control verdicts—for example, `api.ipquery.io` assigns `Hosting = 0` risk score while `ipnet.coffee` deducts purity points for datacenter/server rDNS attributes even when all DNSBL checks are 0.
- **HTTP status != Account or region eligibility**: Unauthenticated `200`, `401`, or `405` responses from an AI endpoint (or a clean IP score) do not prove the region or account is eligible for logged-in use.
- **No fabricated composite scores**: Report each source's raw score, deduction factors/flags, and exact valid-score coverage. Keep missing, timed-out, or blocked fields explicitly as unknown / unavailable—never default missing risk flags to `false` or `0`.

## 4. Reference APIs & External Tools (Optional, Non-Binding)

Treat these as optional reference knowledge rather than hard dependencies; third-party free endpoints can change rate limits or availability at any time.

| Source | Endpoint / Entry | What It Measures & Notes |
| --- | --- | --- |
| IPQuery | `https://api.ipquery.io/{ip}` (or `/?format=json` for own IP) | Free, no key. Single-IP JSON (bulk disabled). `risk.risk_score` (0–100, lower is cleaner; Hosting=0, VPN=15, Proxy=25–30, Malicious=85–90, Tor=100) + boolean flags. |
| ipnet.coffee | `https://ipnet.coffee/api/v1/ip/{ip}` (or `/me`) | Independent site (unrelated to ip.net.coffee). Free non-commercial tier, no key. `score` (0–100, higher is purer) + dynamic deduction factors + DNSBL/proxy attributes. Respect non-commercial ToS. |
| IPPure | `https://my.ippure.com/v1/info` | Current-exit JSON with fraud score, residential/broadcast flags. Frequently returns Cloudflare 403 on some datacenter exits—preflight first. |
| IPinfo | `https://ipinfo.io/{ip}/json` (or `/json`) | Basic ASN/org/geo attributes; anonymous requests hit 429 quickly. |
| ipapi.is | `https://api.ipapi.is/?q={ip}` | Network/organization abuse attributes; can hit TLS/connection issues on some exits. |
| IPQuality | `https://github.com/xykt/IPQuality` | Deep multi-database CLI audit tool when the user wants full multi-DB inspection. |
| 1ms IPQS / Unlock | `https://github.com/yt1988/ip-quality-test`, `https://github.com/yt1988/unlock-check` | Open-source self-hostable IP quality & service unlock reference tools. |
| 1ms Who | `https://who.1ms.dog` | Browser-side environment & fingerprint consistency check (requires a real browser, not curl). |
