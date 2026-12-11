# Mihomo Routing Evaluation & Node Quality Assessment

Load this reference on demand when performing global routing audits, node re-allocation, or node/IP quality checks. Skip it for routine node switches, DNS checks, or single-connection troubleshooting.

## 1. Routing & Architecture Evaluation Guardrails

- **Start with `scripts/snapshot.py`**: Run `python3 scripts/snapshot.py --include-nodes --include-rules` from the Skill root directory to capture full group membership, listeners, providers, and rule summary in one read-only call instead of chaining dozens of ad-hoc `curl` commands. Never run unsolicited healthchecks across metered `manual` or `reserve` providers.
- **Full configuration reassessment**: For a full configuration review, compare the active configuration, private personal baseline, actual node inventory, billing roles, and user goals. Reuse the recommendation-first workflow in `AGENTS.md` and `deploy/core-selection.md` to reassess core choice, automatic/manual pools, regional groups, service routing, and fixed exits. Recommend changes with evidence; apply them only when requested.
- **Respect user design intent**:
  - `manual` / `reserve` node pools exposed in a `select` group provide intentional user optionality—they do **not** generate automatic traffic and are not a leak or defect.
  - A `fixed-egress` listener bound to a `select` group gives the user an independent, user-controlled exit (as opposed to an unchangeable hardcoded node). Do not recommend removing selectable groups unless the user asks to lock them down or reports real misclicks/billing leakage.
- **Interpret Smart weights accurately**:
  - `/group/weights` reflects Smart's current selection preference—**not** verified traffic percentage or byte share.
  - Low or zero weight does not mean a node has zero fallback value, and a single failed check does not prove long-term outage.
- **Verify official region policies instead of memorizing lists**:
  - Consumer web apps and developer APIs can have different regional availability (for example, Hong Kong availability can differ between Gemini web / Antigravity and Gemini API / AI Studio). Always verify against official pages when region eligibility matters:
    - Anthropic: `https://www.anthropic.com/supported-countries`
    - OpenAI: `https://platform.openai.com/docs/supported-countries`
    - Google Gemini / AI Studio: `https://ai.google.dev/gemini-api/docs/available-regions`

## 2. Two-Stage Node & IP Quality Methodology

Never switch the user's daily main proxy groups (`国外流量`, `全网优选`, `PROXY`, `GLOBAL`) during batch checks, and never write ad-hoc scripts that slice JSON responses or skip state restoration. Use `scripts/probe.py` (resolved relative to the Skill root) in two decoupled stages:

### Stage 1: Identify Public Exit IPs Over an Isolated Channel

- **Physical prerequisite**: Batch node switching requires a **verified isolated `Selector` group paired with its own loopback HTTP `listener` port** in the active Mihomo config (`probe.py egress` verifies `Selector` type, loopback HTTP host, `listener.port <-> listener.proxy` binding, and a restorable `now` selection before switching; it also excludes nested groups, disables redirects on explicit proxy requests, and performs best-effort restore + state verification on exit). Confirm that `--config` points to the **currently running** config and that the test group is idle (not carrying active user traffic). If no isolated listener exists, use `probe.py egress --current-only` or stop and ask the user.
- **Optional reusable diagnostic exit (`mihomo-native`)**: When a user opts into deep node/IP evaluation (do not add this by default to every device), you can define a zero-traffic, hidden diagnostic channel in `devices.local.yaml` using existing `extra-proxy-groups` and per-device `listeners` (pick any unused loopback port; clear `extra-proxy-groups: []` on gateways):
  ```yaml
  extra-proxy-groups:
    - name: 诊断出口
      type: select
      hidden: true
      proxies: [REJECT]       # idle default fails closed; zero business rules or auto probes
      use: [provider_a, provider_b]
  devices:
    macos:
      listeners:
        - name: diag-exit
          type: mixed
          port: 20099          # example unused loopback port
          listen: 127.0.0.1
          proxy: 诊断出口
  ```
  During initial deployment, if a verified isolated exit already exists you may probe before cutover; otherwise deploy the base configuration with this optional exit, verify live operation, then run Stage 1/Stage 2 and refine selections.
- Run a small 2–3 node preflight first (`--limit 3`), saving full JSON to a private temp file:
  ```bash
  python3 scripts/probe.py egress \
    --group "<isolated-group>" \
    --proxy "http://127.0.0.1:<port>" \
    --limit 3 \
    --out "$TMPDIR/egress.json"
  ```
- **Large batches & resumability**: For large node pools, run Stage 1 with `--out` in a long-running or background command so outer tool timeouts do not discard progress. `probe.py egress` writes an initial checkpoint (preserving the pre-probe `original_node`) before the first switch and atomically updates `--out` every 5 nodes and on exit/signal; resume an interrupted single-device run with `--resume --out "$TMPDIR/egress.json"`, or re-test failed/untested nodes into the same merged `unique_ips` set with `--retry-failed --out "$TMPDIR/egress.json"` before running Stage 2 (do not reuse a checkpoint file across different devices or concurrent runs).
- A failed or timed-out check on one IP-echo URL only proves that request failed (`ok: false`)—never label the node permanently dead.

### Stage 2: Deduplicate Public IPs & Query Intelligence APIs Separately

- Once Stage 1 restores and verifies the isolated group, multiple nodes sharing the same public exit IP are deduplicated in `unique_ips`.
- Query candidate IP intelligence APIs by public IP without holding any node switch open (by default uses the system network path; pass `--proxy` only if you want a specific stable exit):
  ```bash
  python3 scripts/probe.py query \
    --from-egress "$TMPDIR/egress.json" \
    --endpoint ipquery="https://api.ipquery.io/{ip}" \
    --endpoint ipnet="https://ipnet.coffee/api/v1/ip/{ip}" \
    --limit 3 \
    --out "$TMPDIR/ip_intel.json"
  ```
- Preflight before scaling: Check coverage on 2–3 representative IPs first. Drop endpoints that return 403/Cloudflare challenges, 429, or TLS errors rather than hammering them or trying to bypass rate limits.
- Clean up temporary JSON files after reporting.

## 3. Evidence & Scoring Discipline

- **Same exit IP != same transport path**: Multiple nodes resolving to the same public exit IP (or `/24` subnet) can still have distinct entry points, transit routes, congestion profiles, and failure domains. Never recommend deleting or hiding routes solely for exit-IP deduplication, and do not equate `/24` concentration with a single shared failure domain.
- **Distinguish flat-rate vs. metered billing**: Remaining quota percentage is not marginal cost. Never recommend shifting bulk traffic onto pay-as-you-go / metered plans just because their remaining balance percentage is high.
- **Separate statistical units & exact coverage**: Report reachability/availability per **node**, and IP risk/reputation per **unique public IP**. Always state exact queried coverage (`json_ok / total_queried`) without extrapolating unqueried IPs into the reported denominator or numerator.
- **ASN / Hosting != Abuse**: Datacenter IPs (such as AWS) are not automatically low quality. Different databases measure different risk attributes and are not official platform risk-control verdicts—for example, `api.ipquery.io` assigns `Hosting = 0` risk score while `ipnet.coffee` deducts purity points for datacenter/server rDNS attributes even when all DNSBL checks are 0.
- **HTTP status != Account or region eligibility**: Unauthenticated `200`, `401`, or `405` responses from an AI endpoint do not prove the region or IP is accepted for logged-in use.
- **No fabricated composite scores**: Report each source's raw score, deduction factors/flags, and exact coverage (`json_ok` / `total`). Keep missing, timed-out, or blocked fields explicitly as unknown / unavailable—never default missing risk flags to `false` or `0`.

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
