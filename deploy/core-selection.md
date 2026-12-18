# Core Selection Guide: Standard Mihomo vs. Mihomo Smart

`mihomo-native` supports both the official **Standard Mihomo** core and the **Mihomo Smart** core on desktops and OpenWrt gateways (native `procd` or OpenClash). Both cores share the exact same routing rules (`.mrs`), DNS policy, on-demand service/fixed-egress groups, and Zashboard interface—only the **enabled hidden region groups** (when `roles.automatic` is non-empty) change their selection strategy.

## Quick Comparison

| Dimension | Standard Mihomo (`core: standard`) | Mihomo Smart (`core: smart`) |
| --- | --- | --- |
| **Upstream** | [MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo/releases) (stable releases) | [vernesong/mihomo](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (rolling Alpha-Smart) |
| **Region selection** | `url-test` (active latency probe with `tolerance: 50`) | `smart` (live connection success, latency, throughput, target/ASN affinity, failure penalty) |
| **Recommended for (heuristic)** | Small automatic pools (e.g. `<= 5` nodes with few per region) or pure-manual/self-hosted pools, predictable latency selection, low-RAM routers, or official stable / package-manager updates | Larger automatic pools (e.g. `> 5` nodes overall or `> 3` within a region), multi-provider setups where probe latency diverges from real throughput, or `policy-priority` weighting |
| **Renderer fallback (when unset)** | `kind: client` (when both device & top-level `core` are omitted) | `kind: gateway` / `gateway-native` (when both device & top-level `core` are omitted) |
| **Maintenance** | Distro package managers (`pacman`, `brew`) or official releases | Upstream Alpha packages/binaries (tracked separately from official releases) |
| **Extra runtime state** | `cache.db` (selected nodes & Fake-IP) | Shared `cache.db` (Smart stats) + auto-downloaded `<HomeDir>/ASN.mmdb` when `prefer-asn: true` |

## Configuring `core` in `devices.local.yaml`

Set `core` at top level as your personal baseline or per device when a specific machine needs a different core (**precedence: device `core` > top-level `core` > backward-compatible fallback `standard` on clients / `smart` on gateways**). Switching `core: smart` changes **only** the enabled hidden region groups (`全网优选` plus any configured `regions`, e.g. `香港优选`, `日本优选`, `新加坡优选`, `美国优选`) to `type: smart` with `prefer-asn: true`, `uselightgbm: false`, `collectdata: false`, `lazy: true`, `empty-fallback: REJECT`, and top-level `lgbm-auto-update: false`—all visible business groups, AI fallback probes, optional fixed-egress listeners, `manual`/`reserve` zero health-check boundaries, `.mrs` rulesets, and DNS/TUN settings stay unchanged:

```yaml
devices:
  linux:
    kind: client
    core: smart
    # Optional Smart tuning (applied on top of the Smart baseline):
    # region-group-defaults:
    #   policy-priority: "IEPL:1.15"
```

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

Smart publishes rolling Alpha builds under [vernesong/mihomo `Prerelease-Alpha`](https://github.com/vernesong/mihomo/releases/tag/Prerelease-Alpha) (note: the latest `Alpha` branch HEAD may be ahead of the latest published release asset). Enumerate the actual release assets for your exact CPU architecture (`amd64` / `arm64`) and verify SHA256 against `checksums.txt` before running the binary:

- **Linux**: `.gz`, `.deb`, `.rpm`, and Arch `.pkg.tar.zst` assets are published directly on `Prerelease-Alpha`. To avoid package managers (`pacman`, `apt`, `dnf`) silently replacing Smart with official Mihomo—or to make A/B rollback trivial—you can either install Smart to `/usr/local/bin/mihomo-smart` and point a `systemd` drop-in (`systemctl edit mihomo`) at it, or hold/ignore the distro `mihomo` package if using the upstream package.
- **macOS**: `mihomo-darwin-arm64-alpha-smart-{sha}.gz` (Apple Silicon) and `mihomo-darwin-amd64-alpha-smart-{sha}.gz` (Intel). Keep the standalone binary separated from Homebrew-managed paths (see [`macos/README.md`](./macos/README.md)) and update `ProgramArguments` in `com.mihomo.daemon.plist` to match.
- **Windows**: `mihomo-windows-amd64-alpha-smart-{sha}.zip` and `mihomo-windows-arm64-alpha-smart-{sha}.zip`. Replace `C:\ProgramData\mihomo\mihomo.exe` while the WinSW service is stopped.
- **OpenWrt**: Install the matching architecture binary directly to `/usr/bin/mihomo` for native `procd` deployments (`deploy/openwrt/README.md`), or use OpenClash's Smart-capable `clash_meta` core.

## Upgrading & Switching Cores Safely

- **Binary and config must match**: Official `MetaCubeX/mihomo` cannot load `type: smart` groups. Always back up both the working binary and `config.yaml`, validate the rendered candidate config with the **target** binary (`<target-binary> -t -d <HomeDir> -f config.yaml.new`), then switch both together.
- **Critical upgrade pitfall (`release` vs `alpha`/`auto` channel)**: In Smart's built-in updater (`POST /upgrade`), `channel=alpha` (and `auto` when already running `alpha-smart`) stays on Smart, whereas `channel=release` downloads **official `MetaCubeX/mihomo`**, which strips Smart support and breaks `type: smart` configs. Built-in / Zashboard auto-upgrade is supported for standalone binaries, though controlled upgrades (checksum + `-t` validation) remain the project default; never use the built-in updater to overwrite a package-manager-owned binary.
- **Verification after switching to Smart**: Beyond standard connectivity checks, verify Zashboard Smart weights (`GET /group/weights`), UDP/QUIC guard behavior on AI services (Smart group `SupportUDP()` checks `!disableUDP` rather than pre-scanning every leaf node), and on macOS re-verify sleep/wake and network switching.
