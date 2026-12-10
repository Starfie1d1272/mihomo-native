#!/usr/bin/env python3
"""Deterministic Mihomo v5.0 config renderer.

Combines base.yaml + (client.yaml | gateway.yaml) + a device specification
into a standard Mihomo YAML configuration without introducing a template DSL.
"""

from __future__ import annotations

import argparse
import copy
import os
import tempfile
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parent


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise SystemExit(f"Expected YAML mapping in {path}, got {type(data).__name__}")
    return data


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge dicts; lists and scalars are replaced explicitly."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


VALID_CORES = ("standard", "smart")
SMART_ONLY_GROUP_KEYS = (
    "prefer-asn",
    "uselightgbm",
    "collectdata",
    "sample-rate",
    "policy-priority",
)
SMART_ONLY_TOP_LEVEL_KEYS = (
    "lgbm-auto-update",
    "lgbm-update-interval",
    "lgbm-url",
)
DISALLOWED_REGION_OVERRIDE_KEYS = (
    "include-all",
    "include-all-providers",
    "include-all-proxies",
    "proxies",
)
SMART_REGION_OVERLAY: dict[str, Any] = {
    "type": "smart",
    "prefer-asn": True,
    "uselightgbm": False,
    "collectdata": False,
}


def resolve_core(kind: str, device: dict[str, Any]) -> str:
    """Resolve effective core mode ('standard' or 'smart') for a device."""
    core = device.get("core")
    if core is None:
        return "smart" if kind == "gateway" else "standard"
    if core not in VALID_CORES:
        raise ValueError(f"Invalid core '{core}': expected one of {VALID_CORES}")
    return str(core)


def validate_spec(spec: dict[str, Any]) -> None:
    """Validate provider roles, health-check boundaries, and device/core contracts."""
    if not isinstance(spec, dict):
        raise ValueError("Device spec must be a YAML mapping")

    providers = spec.get("providers")
    if not isinstance(providers, dict) or not providers:
        raise ValueError("Device spec must define a non-empty 'providers' mapping")

    roles = spec.get("roles")
    if not isinstance(roles, dict):
        raise ValueError("Device spec must define a 'roles' mapping")

    for role_name in ("automatic", "manual", "reserve"):
        members = roles.get(role_name, [])
        if not isinstance(members, list):
            raise ValueError(f"roles.{role_name} must be a list")
        for p_name in members:
            if p_name not in providers:
                raise ValueError(f"roles.{role_name} references unknown provider '{p_name}'")

    auto_set = set(roles.get("automatic", []))
    manual_set = set(roles.get("manual", []))
    reserve_set = set(roles.get("reserve", []))

    if not auto_set:
        raise ValueError("roles.automatic must contain at least one provider")
    if not manual_set:
        raise ValueError(
            "roles.manual must contain at least one provider (Claude does not silently fall back to automatic)"
        )

    no_probe_only = (manual_set | reserve_set) - auto_set
    for p_name in sorted(no_probe_only):
        hc = providers[p_name].get("health-check", {})
        if isinstance(hc, dict) and hc.get("enable", False):
            raise ValueError(
                f"Provider '{p_name}' is in manual/reserve role and must set health-check.enable: false"
            )

    devices = spec.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ValueError("Device spec must define a non-empty 'devices' mapping")

    for dev_name, dev_cfg in devices.items():
        if not isinstance(dev_cfg, dict):
            raise ValueError(f"Device '{dev_name}' must be a YAML mapping")
        kind = dev_cfg.get("kind")
        if kind not in ("client", "gateway"):
            raise ValueError(f"Device '{dev_name}' has invalid kind '{kind}'")
        core = resolve_core(kind, dev_cfg)
        expected_type = "smart" if core == "smart" else "url-test"

        if "region-group-defaults" in dev_cfg:
            rg_override = dev_cfg["region-group-defaults"]
            if not isinstance(rg_override, dict):
                raise ValueError(f"Device '{dev_name}' region-group-defaults must be a YAML mapping")
            if "type" in rg_override and rg_override["type"] != expected_type:
                raise ValueError(
                    f"Device '{dev_name}' sets region-group-defaults.type={rg_override['type']!r}, "
                    f"which conflicts with core='{core}' (expected '{expected_type}')"
                )
            disallowed = [k for k in DISALLOWED_REGION_OVERRIDE_KEYS if k in rg_override]
            if disallowed:
                raise ValueError(
                    f"Device '{dev_name}' region-group-defaults cannot set automatic-pool bypass "
                    f"keys: {', '.join(disallowed)}"
                )
            if core == "standard":
                bad_group_keys = [k for k in SMART_ONLY_GROUP_KEYS if k in rg_override]
                if bad_group_keys:
                    raise ValueError(
                        f"Device '{dev_name}' uses core='standard' and cannot set Smart-only "
                        f"region-group-defaults keys: {', '.join(bad_group_keys)}"
                    )

        if core == "standard":
            bad_top_keys = [k for k in SMART_ONLY_TOP_LEVEL_KEYS if k in dev_cfg]
            prof = dev_cfg.get("profile")
            if isinstance(prof, dict) and "smart-collector-size" in prof:
                bad_top_keys.append("profile.smart-collector-size")
            if bad_top_keys:
                raise ValueError(
                    f"Device '{dev_name}' uses core='standard' and cannot set Smart-only "
                    f"options: {', '.join(bad_top_keys)}"
                )


def build_proxy_groups(
    base: dict[str, Any],
    profile: dict[str, Any],
    spec: dict[str, Any],
    device: dict[str, Any],
    core: str,
) -> list[dict[str, Any]]:
    roles = spec.get("roles", {})
    auto_providers = list(roles.get("automatic", []))
    manual_providers = list(roles.get("manual", []))
    reserve_providers = list(roles.get("reserve", []))
    manual_and_reserve = list(dict.fromkeys(manual_providers + reserve_providers))

    region_filters = deep_merge(
        base.get("region-filters", {}),
        spec.get("region-filters", {}),
    )
    base_defaults = deep_merge(
        base.get("region-group-defaults", {}),
        profile.get("region-group-defaults", {}),
    )
    if core == "smart":
        base_defaults.update(SMART_REGION_OVERLAY)
    else:
        base_defaults["type"] = "url-test"
        for smart_key in SMART_ONLY_GROUP_KEYS:
            base_defaults.pop(smart_key, None)

    defaults = deep_merge(
        base_defaults,
        device.get("region-group-defaults", {}),
    )
    default_selected = spec.get("default-selected", {})

    def apply_default_selected(group: dict[str, Any]) -> dict[str, Any]:
        selected = default_selected.get(group["name"])
        if selected:
            group["default-selected"] = selected
        return group

    # 1. Visible business entry groups (5 groups shared across all targets)
    groups: list[dict[str, Any]] = [
        {
            "name": "国外流量",
            "type": "select",
            "proxies": [
                "全网优选",
                "香港优选",
                "日本优选",
                "新加坡优选",
                "美国优选",
                "DIRECT",
            ],
            **({"use": manual_and_reserve} if manual_and_reserve else {}),
        },
        apply_default_selected(
            {
                "name": "Claude",
                "type": "select",
                "use": manual_providers,
                "filter": region_filters["claude"],
                "empty-fallback": "REJECT",
            }
        ),
        apply_default_selected(
            {
                "name": "Google",
                "type": "select",
                "proxies": [
                    "Google自动",
                    "美国优选",
                    "日本优选",
                    "新加坡优选",
                    "香港优选",
                ],
                "use": manual_providers,
                "filter": region_filters["google"],
                "empty-fallback": "REJECT",
            }
        ),
        apply_default_selected(
            {
                "name": "ChatGPT/Codex",
                "type": "select",
                "proxies": [
                    "ChatGPT自动",
                    "日本优选",
                    "新加坡优选",
                    "美国优选",
                ],
                "use": manual_providers,
                "filter": region_filters["openai"],
            }
        ),
        apply_default_selected(
            {
                "name": "AI普通服务",
                "type": "select",
                "proxies": [
                    "日本优选",
                    "新加坡优选",
                    "美国优选",
                    "全网优选",
                ],
                "use": manual_providers,
                "filter": region_filters["ai-general"],
            }
        ),
    ]

    # 2. Client-only fixed-egress groups (3 visible groups -> 8 total on client)
    if profile.get("enable-fixed-egress-groups", False):
        fixed_specs = [
            ("固定出口·美国", region_filters["us"]),
            ("固定出口·日本", region_filters["jp"]),
            ("固定出口·德国", region_filters["de"]),
        ]
        for name, flt in fixed_specs:
            groups.append(
                apply_default_selected(
                    {
                        "name": name,
                        "type": "select",
                        "use": manual_and_reserve,
                        "filter": flt,
                        "empty-fallback": "REJECT",
                    }
                )
            )

    # 3. Hidden region capability groups (5 hidden groups, automatic pool only)
    # Explicit empty-fallback: REJECT prevents Mihomo's default COMPATIBLE (DIRECT) leak.
    region_defs = [
        ("全网优选", None),
        ("香港优选", region_filters["hk"]),
        ("日本优选", region_filters["jp"]),
        ("新加坡优选", region_filters["sg"]),
        ("美国优选", region_filters["us"]),
    ]
    for name, flt in region_defs:
        group = {
            "name": name,
            **copy.deepcopy(defaults),
            "hidden": True,
            "use": auto_providers,
            "empty-fallback": "REJECT",
        }
        if flt:
            group["filter"] = flt
        groups.append(group)

    # 4. Hidden AI auto-probe fallback groups (2 hidden groups, automatic pool only)
    groups.extend(
        [
            {
                "name": "ChatGPT自动",
                "type": "fallback",
                "hidden": True,
                "use": auto_providers,
                "filter": region_filters["jp"],
                "url": "https://chatgpt.com/robots.txt",
                "interval": 60,
                "timeout": 8000,
                "max-failed-times": 2,
                "expected-status": "200",
                "lazy": True,
                "empty-fallback": "REJECT",
            },
            {
                "name": "Google自动",
                "type": "fallback",
                "hidden": True,
                "use": auto_providers,
                "filter": region_filters["jp"],
                "url": "https://gemini.google.com/",
                "interval": 60,
                "timeout": 5000,
                "max-failed-times": 2,
                "expected-status": "200-399",
                "lazy": True,
                "empty-fallback": "REJECT",
            },
        ]
    )
    return groups


def build_rules(
    base: dict[str, Any],
    profile: dict[str, Any],
    device: dict[str, Any],
) -> list[str]:
    sections = base.get("rule-sections", {})
    rules: list[str] = []
    rules.extend(sections.get("local", []))
    rules.extend(device.get("extra-rules", []))
    rules.extend(sections.get("service", []))

    enable_ads = device.get("enable-ads-rule", profile.get("enable-ads-rule", False))
    if enable_ads:
        rules.extend(sections.get("ads", []))

    direct_rules = list(sections.get("direct", []))
    if device.get("cn-ip-no-resolve", False):
        direct_rules = [
            f"{r},no-resolve" if r == "RULE-SET,cn-ip,DIRECT" else r
            for r in direct_rules
        ]
    rules.extend(direct_rules)
    rules.extend(sections.get("final", []))
    return rules


def render_device(device_name: str, spec: dict[str, Any]) -> dict[str, Any]:
    validate_spec(spec)
    devices = spec.get("devices", {})
    if device_name not in devices:
        available = ", ".join(sorted(devices))
        raise SystemExit(f"Unknown device '{device_name}'. Available: {available}")

    device = copy.deepcopy(devices[device_name])
    kind = device.pop("kind")
    if kind not in ("client", "gateway"):
        raise SystemExit(f"Invalid kind '{kind}' for device '{device_name}'")
    core = resolve_core(kind, device)

    base = load_yaml(ROOT / "base.yaml")
    profile = load_yaml(ROOT / f"{kind}.yaml")

    base_clean = {
        k: v
        for k, v in base.items()
        if k not in ("rule-anchor", "region-filters", "rule-sections", "region-group-defaults")
    }
    profile_clean = {
        k: v
        for k, v in profile.items()
        if k not in ("region-group-defaults", "enable-ads-rule", "enable-fixed-egress-groups")
    }

    extra_fake_ip = device.pop("extra-fake-ip-filter", [])
    device_meta_keys = (
        "core",
        "extra-rules",
        "enable-ads-rule",
        "cn-ip-no-resolve",
        "region-group-defaults",
    )
    device_overrides = {k: v for k, v in device.items() if k not in device_meta_keys}

    config = deep_merge(base_clean, profile_clean)
    config = deep_merge(config, device_overrides)

    if core == "smart" and "lgbm-auto-update" not in config:
        config["lgbm-auto-update"] = False
    elif core == "standard":
        for smart_top_key in SMART_ONLY_TOP_LEVEL_KEYS:
            config.pop(smart_top_key, None)

    # Allow top-level controller secret injection from private spec
    if "secret" not in config and spec.get("secret"):
        config["secret"] = spec["secret"]

    if extra_fake_ip and isinstance(config.get("dns"), dict):
        flt = list(config["dns"].get("fake-ip-filter", []))
        for item in extra_fake_ip:
            if item not in flt:
                flt.append(item)
        config["dns"]["fake-ip-filter"] = flt

    config["proxy-providers"] = copy.deepcopy(spec.get("providers", {}))
    config["proxy-groups"] = build_proxy_groups(base, profile, spec, device, core)
    config["rules"] = build_rules(base, profile, device)
    return config


def write_config_atomic(out_path: Path, name: str, rendered: dict[str, Any]) -> None:
    """Write rendered YAML atomically via tempfile.mkstemp (0600 on POSIX) + os.replace."""
    content = (
        f"# Generated by render.py for target '{name}' — do not hand-edit.\n"
        + yaml.safe_dump(
            rendered,
            allow_unicode=True,
            sort_keys=False,
            width=120,
        )
    )
    fd, tmp_name = tempfile.mkstemp(prefix=f".{out_path.name}.", dir=out_path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_path, out_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Mihomo v5.0 YAML configs.")
    parser.add_argument(
        "--devices",
        type=Path,
        default=ROOT / "devices.example.yaml",
        help="Path to devices YAML (default: devices.example.yaml)",
    )
    parser.add_argument(
        "--target",
        action="append",
        help="Device name to render (repeatable; defaults to all devices)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "dist",
        help="Output directory (default: ./dist)",
    )
    args = parser.parse_args()

    spec = load_yaml(args.devices)
    validate_spec(spec)
    targets = args.target or list(spec.get("devices", {}).keys())
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for name in targets:
        rendered = render_device(name, spec)
        out_path = args.out_dir / f"{name}.yaml"
        write_config_atomic(out_path, name, rendered)
        print(f"Rendered {out_path}")


if __name__ == "__main__":
    main()
