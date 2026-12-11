# Mihomo Routing Evaluation & Node Quality Assessment

Load this reference on demand when performing global routing audits, node re-allocation, or node/IP quality checks. Skip it for routine node switches, DNS checks, or single-connection troubleshooting.

## 1. Routing & Architecture Evaluation Guardrails

- **Start with `scripts/snapshot.py`**: Capture runtime state in one read-only call instead of chaining dozens of ad-hoc `curl` commands. Never run unsolicited healthchecks across metered `manual` or `reserve` providers.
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

Never switch the user's daily main proxy groups (`国外流量`, `全网优选`, `PROXY`, `GLOBAL`) during batch checks, and never write ad-hoc scripts that slice JSON responses or omit `try/finally` restoration. Use `scripts/probe.py` in two decoupled stages:

### Stage 1: Identify Exit IPs Over an Isolated Channel

- **Physical prerequisite**: Switching nodes without disrupting daily traffic requires an **isolated, user-authorized `Selector` group paired with its own loopback proxy port** (e.g. a dedicated `fixed-egress` listener). If no isolated exit exists, stop and ask the user whether to check only current exits (`probe.py egress --current-only`) or temporarily authorize a specific group.
- Run a small 2–3 node preflight first (`--limit 3`), saving full JSON to a temporary file (`--out /tmp/egress.json`):
  ```bash
  python3 skills/mihomo/scripts/probe.py egress \
    --group "<isolated-group>" \
    --proxy "http://127.0.0.1:<port>" \
    --limit 3 \
    --out /tmp/egress.json
  ```
- A failed or timed-out check on one IP-echo URL only proves that request failed (`ok: false`)—never label the node permanently dead.

### Stage 2: Deduplicate Public IPs & Query Intelligence APIs Directly

- Once Stage 1 restores the isolated group, multiple nodes sharing the same exit IP are already deduplicated in `unique_ips`.
- Query candidate IP intelligence APIs directly by IP without holding any node switch open:
  ```bash
  python3 skills/mihomo/scripts/probe.py query \
    --from-egress /tmp/egress.json \
    --endpoint ipquery="https://api.ipquery.io/{ip}" \
    --endpoint ipnet="https://ipnet.coffee/api/v1/ip/{ip}" \
    --limit 3 \
    --out /tmp/ip_intel.json
  ```
- Preflight before scaling: Check coverage on 2–3 representative IPs first. Drop endpoints that return 403/Cloudflare challenges, 429, or TLS errors from the current network rather than hammering them or trying to bypass rate limits.
- Clean up temporary `/tmp/*.json` files after reporting.

## 3. Evidence & Scoring Discipline

- **ASN / Hosting != Abuse**: Datacenter IPs (such as AWS) are not automatically low quality. Different databases measure different things—for example, `api.ipquery.io` assigns `Hosting = 0` risk score while `ipnet.coffee` deducts purity points for datacenter/server rDNS attributes even when all DNSBL checks are 0.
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
