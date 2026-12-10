#!/usr/bin/env python3
"""Deterministic Mihomo v5.0 config renderer.

Combines base.yaml + (client.yaml | gateway.yaml) + a device specification
into a standard Mihomo YAML configuration without introducing a template DSL.
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parent


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data or {}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge dicts; lists and scalars are replaced explicitly."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def build_proxy_groups(
    base: dict[str, Any],
    profile: dict[str, Any],
    spec: dict[str, Any],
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
    defaults = copy.deepcopy(profile.get("region-group-defaults", {}))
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
                "use": manual_providers or auto_providers,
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
                **({"use": manual_providers, "filter": region_filters["google"]} if manual_providers else {}),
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
                **({"use": manual_providers, "filter": region_filters["openai"]} if manual_providers else {}),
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
                **({"use": manual_providers, "filter": region_filters["ai-general"]} if manual_providers else {}),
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
        fixed_use = manual_and_reserve or auto_providers
        for name, flt in fixed_specs:
            groups.append(
                apply_default_selected(
                    {
                        "name": name,
                        "type": "select",
                        "use": fixed_use,
                        "filter": flt,
                        "empty-fallback": "REJECT",
                    }
                )
            )

    # 3. Hidden region capability groups (5 hidden groups, automatic pool only)
    region_defs = [
        ("全网优选", None),
        ("香港优选", region_filters["hk"]),
        ("日本优选", region_filters["jp"]),
        ("新加坡优选", region_filters["sg"]),
        ("美国优选", region_filters["us"]),
    ]
    for name, flt in region_defs:
        group = {"name": name, **copy.deepcopy(defaults), "hidden": True, "use": auto_providers}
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
    devices = spec.get("devices", {})
    if device_name not in devices:
        available = ", ".join(sorted(devices))
        raise SystemExit(f"Unknown device '{device_name}'. Available: {available}")

    device = copy.deepcopy(devices[device_name])
    kind = device.pop("kind")
    if kind not in ("client", "gateway"):
        raise SystemExit(f"Invalid kind '{kind}' for device '{device_name}'")

    base = load_yaml(ROOT / "base.yaml")
    profile = load_yaml(ROOT / f"{kind}.yaml")

    # Strip internal builder metadata keys
    base_clean = {
        k: v
        for k, v in base.items()
        if k not in ("rule-anchor", "region-filters", "rule-sections")
    }
    profile_clean = {
        k: v
        for k, v in profile.items()
        if k not in ("region-group-defaults", "enable-ads-rule", "enable-fixed-egress-groups")
    }

    extra_fake_ip = device.pop("extra-fake-ip-filter", [])
    device_meta_keys = ("extra-rules", "enable-ads-rule", "cn-ip-no-resolve")
    device_overrides = {k: v for k, v in device.items() if k not in device_meta_keys}

    config = deep_merge(base_clean, profile_clean)
    config = deep_merge(config, device_overrides)

    if extra_fake_ip and isinstance(config.get("dns"), dict):
        flt = list(config["dns"].get("fake-ip-filter", []))
        for item in extra_fake_ip:
            if item not in flt:
                flt.append(item)
        config["dns"]["fake-ip-filter"] = flt

    config["proxy-providers"] = copy.deepcopy(spec.get("providers", {}))
    config["proxy-groups"] = build_proxy_groups(base, profile, spec)
    config["rules"] = build_rules(base, profile, device)

    # Order top-level keys cleanly for readability
    ordered: dict[str, Any] = {}
    preferred_order = [
        "mode",
        "allow-lan",
        "log-level",
        "ipv6",
        "geodata-loader",
        "lgbm-auto-update",
        "unified-delay",
        "tcp-concurrent",
        "find-process-mode",
        "profile",
        "external-controller",
        "external-ui",
        "external-ui-url",
        "tun",
        "dns",
        "sniffer",
        "listeners",
        "proxy-providers",
        "proxy-groups",
        "rule-providers",
        "rules",
    ]
    for key in preferred_order:
        if key in config:
            ordered[key] = config[key]
    for key, value in config.items():
        if key not in ordered:
            ordered[key] = value
    return ordered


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
    targets = args.target or list(spec.get("devices", {}).keys())
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for name in targets:
        rendered = render_device(name, spec)
        out_path = args.out_dir / f"{name}.yaml"
        with out_path.open("w", encoding="utf-8") as fh:
            fh.write(f"# Generated by render.py for target '{name}' — do not hand-edit.\n")
            yaml.safe_dump(
                rendered,
                fh,
                allow_unicode=True,
                sort_keys=False,
                width=120,
            )
        print(f"Rendered {out_path}")


if __name__ == "__main__":
    main()
