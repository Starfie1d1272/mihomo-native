# Core Selection Guide: Standard Mihomo vs. Mihomo Smart

`mihomo-unified-config` supports both the official **Standard Mihomo** core and the **Mihomo Smart** core on desktops and OpenClash gateways. Both cores share the exact same routing rules (`.mrs`), DNS policy, fixed-egress groups, and Zashboard interface—only the **5 hidden region groups** change their selection strategy.

## Quick Comparison

| Dimension | Standard Mihomo (`core: standard`) | Mihomo Smart (`core: smart`) |
| --- | --- | --- |
| **Upstream** | [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases) (stable releases) | [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (rolling Alpha-Smart) |
| **Default on** | Desktop (`linux`, `macos`, `windows`) | OpenClash gateways (`gateway-home`, `gateway-dorm`) |
| **Region selection** | `url-test` (active latency probe with `tolerance: 50`) | `smart` (live connection success, latency, throughput, target/ASN affinity, failure penalty) |
| **Node weighting** | Standard provider/group filtering | Optional `policy-priority` (e.g. `"IEPL:1.15"`) |
| **Maintenance** | Distro package managers (`pacman`, `brew`) or official releases | Upstream Alpha packages/binaries (track rolling builds separately from official releases) |
| **Extra runtime state** | `cache.db` (selected nodes & Fake-IP) | Shared `cache.db` (`smart_stats` bucket) + auto-downloaded `<HomeDir>/ASN.mmdb` when `prefer-asn: true` |

**How to choose:**
- Choose **Standard (`core: standard`)** if you want official stable releases, package-manager auto-updates, and simple, predictable latency-based selection.
- Choose **Smart (`core: smart`)** if you have multiple providers or nodes where probe latency does not match real-world throughput (e.g. GitHub Releases, package registries, streaming), or want `policy-priority` weighting without maintaining separate groups.

## Configuring `core` in `devices.local.yaml`

Set `core` per device in your private `devices.local.yaml` (omitting `core` keeps the defaults: `standard` on clients, `smart` on gateways):

```yaml
devices:
  linux:
    kind: client
    core: smart
    # Optional Smart tuning (applied on top of the Smart baseline):
    # region-group-defaults:
    #   policy-priority: "IEPL:1.15"
```

### What `core: smart` Changes (and What Stays Unchanged)

- **Changed**: The 5 hidden region groups (`全网优选`, `香港优选`, `日本优选`, `新加坡优选`, `美国优选`) switch to `type: smart` with `prefer-asn: true`, `uselightgbm: false`, `collectdata: false`, `lazy: true`, and `empty-fallback: REJECT`, and top-level `lgbm-auto-update: false` is set.
- **Unchanged**: All 8 client (or 5 gateway) visible business groups, `Claude` manual-only isolation, `ChatGPT自动` / `Google自动` business fallback probes, fixed-country listeners, `manual`/`reserve` zero health-check boundaries, `.mrs` rulesets, and DNS/TUN settings.

### Important Smart Parameter & Behavior Boundaries

- **Does not guarantee a permanent public egress IP**: Smart attempts to reuse suitable nodes for the same target, but failures, probes, or cache shifts can rotate nodes. Keep manual or fixed-egress groups (`Claude`, `固定出口·*`) for identity- or session-sensitive services.
- **Smart works without LightGBM**: Keeping `uselightgbm: false` does **not** fall back to `url-test`. Pre-trained models ([LightGBM-Model releases](https://github.com/vernesong/mihomo/releases/tag/LightGBM-Model)) are optional; enabling LightGBM auto-downloads `Model.bin` if missing or invalid (prepare it beforehand if bootstrap access is unavailable). Start without it and keep off on low-RAM routers.
- **Keep `collectdata: false`**: Disabling it does not stop Smart learning. Enabling it writes `<HomeDir>/smart_weight_data.csv` (up to 100 MiB) with visited domains/IPs/ASNs for offline training and does not train locally (`sample-rate: 0` does **not** disable collection).
- **`tolerance` in Smart**: `tolerance: 50` (inherited from `base.yaml`) is a starting value, not an upstream optimal constant; in Smart it preserves existing ordering within the tolerance band rather than acting identically to `url-test`'s switch threshold.
- **`policy-priority` semantics**: Matches node names/regex (provider `additional-prefix` works), stops at the **first** match, and requires positive numbers (`> 1` raises, `< 1` lowers; `<= 0` invalid). Some selection paths compare priority before latency, so start unweighted and tune gradually in your private config.
- **`prefer-asn: true` and `ASN.mmdb`**: Auto-downloads `<HomeDir>/ASN.mmdb` (complementary to `.mrs`—do not reintroduce `GeoSite.dat`/`GeoIP.dat`) and may trigger extra DNS lookups.
- **Deprecated `strategy` option**: Upstream removed `strategy:`; do not copy it from older tutorials.
- **Per-device state isolation (`cache.db`)**: Smart stores statistics in the `smart_stats` bucket inside `cache.db`, keyed by config filename + group + target + node. Never sync `cache.db` across devices, and keep the deployed filename stable (`config.yaml`).

## Platform Installation Sources (Smart Core)

Smart publishes rolling Alpha builds under [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (note: the latest `Alpha` branch HEAD may be ahead of the latest published release asset). Always match your exact CPU architecture (`amd64` / `arm64`):

- **Linux**: `.gz`, `.deb`, `.rpm`, and Arch `.pkg.tar.zst` assets are published directly on `Prerelease-Alpha`. To avoid package managers (`pacman`, `apt`, `dnf`) silently replacing Smart with official Mihomo—or to make A/B rollback trivial—you can either install Smart to `/usr/local/bin/mihomo-smart` and point a `systemd` drop-in (`systemctl edit mihomo`) at it, or hold/ignore the distro `mihomo` package if using the upstream package.
- **macOS**: `darwin-arm64.gz` (Apple Silicon) and `darwin-amd64.gz` (Intel). Install to `/usr/local/bin/mihomo` (or `/usr/local/bin/mihomo-smart` and update `ProgramArguments` in `com.mihomo.daemon.plist`) so `brew upgrade` does not overwrite it.
- **Windows**: `windows-amd64.zip` and `windows-arm64.zip`. Replace `C:\ProgramData\mihomo\mihomo.exe` while the WinSW service is stopped.
- **OpenWrt**: Managed via OpenClash's Smart-capable `clash_meta` core.

## Upgrading & Switching Cores Safely

- **Binary and config must match**: Official `MetaCubeX/mihomo` cannot load `type: smart` groups. Always back up both the working binary and `config.yaml`, validate the rendered candidate config with the **target** binary (`<target-binary> -t -d <HomeDir> -f config.yaml.new`), then switch both together.
- **Critical upgrade pitfall (`release` vs `alpha` channel)**: In Smart's built-in updater (`POST /upgrade`), upgrading via `channel=release` downloads **official `MetaCubeX/mihomo`**, which strips Smart support and breaks `type: smart` configs. Keep Smart updates on `channel=alpha` (or update via your chosen installation channel), and never use the built-in updater to overwrite a package-manager-owned binary.
- **Verification after switching to Smart**: Beyond standard connectivity checks, verify Zashboard Smart weights (`GET /group/weights`), UDP/QUIC guard behavior on AI services (Smart group `SupportUDP()` checks `!disableUDP` rather than pre-scanning every leaf node), and on macOS re-verify sleep/wake and network switching.
