#!/usr/bin/env python3
"""Deterministic Mihomo config renderer.

Combines base.yaml + (client.yaml | gateway.yaml | gateway-native.yaml) + a private device specification
into a standard Mihomo YAML configuration without introducing a template DSL.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import ipaddress
import os
import sys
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


VALID_KINDS = ("client", "gateway", "gateway-native")
GATEWAY_KINDS = ("gateway", "gateway-native")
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

REGION_GROUP_NAMES: dict[str, str] = {
    "hk": "香港优选",
    "tw": "台湾优选",
    "jp": "日本优选",
    "sg": "新加坡优选",
    "kr": "韩国优选",
    "us": "美国优选",
    "de": "德国优选",
    "uk": "英国优选",
}

AUTO_PROBE_GROUP_TYPES = ("url-test", "fallback", "load-balance", "smart")
NATIVE_PORT_KEYS = ("port", "socks-port", "redir-port", "tproxy-port", "mixed-port")

# Thin service metadata. Visible select groups do NOT implicitly attach a region
# filter (which would empty non-region-named static nodes such as `My-VPS`);
# users or agents set `filter:` explicitly when needed, while `auto-fallback`
# uses `fallback_filter` on the automatic pool.
SERVICE_SPECS: dict[str, dict[str, Any]] = {
    "ai": {
        "default_name": "AI",
        "default_udp_guard": True,
        "default_dns": True,
        "prefer_manual_only": False,
    },
    "claude": {
        "default_name": "Claude",
        "default_udp_guard": True,
        "default_dns": True,
        "prefer_manual_only": True,
    },
    "openai": {
        "default_name": "ChatGPT/Codex",
        "default_udp_guard": True,
        "default_dns": True,
        "prefer_manual_only": False,
        "fallback_name": "ChatGPT自动",
        "fallback_filter": "openai",
        "fallback_url": "https://chatgpt.com/robots.txt",
        "fallback_expected_status": "200",
        "fallback_timeout": 8000,
    },
    "google": {
        "default_name": "Google",
        "default_udp_guard": True,
        "default_dns": True,
        "prefer_manual_only": False,
        "fallback_name": "Google自动",
        "fallback_filter": "google",
        "fallback_url": "https://gemini.google.com/",
        "fallback_expected_status": "200-399",
        "fallback_timeout": 5000,
    },
    "ai-general": {
        "default_name": "AI普通服务",
        "default_udp_guard": True,
        "default_dns": True,
        "prefer_manual_only": False,
    },
    "youtube": {
        "default_name": "YouTube",
        "default_udp_guard": False,
        "default_dns": True,
        "prefer_manual_only": False,
    },
    "tiktok": {
        "default_name": "TikTok",
        "default_udp_guard": False,
        "default_dns": False,
        "prefer_manual_only": False,
    },
}

DEVICE_META_KEYS = (
    "core",
    "extra-rules",
    "enable-ads-rule",
    "cn-ip-no-resolve",
    "region-group-defaults",
    "regions",
    "services",
    "fixed-egress",
    "route-overrides",
    "extra-proxy-groups",
    "default-selected",
    "extra-fake-ip-filter",
)


def resolve_core(kind: str, device: dict[str, Any], spec: dict[str, Any] | None = None) -> str:
    """Resolve effective core mode ('standard' or 'smart') for a device."""
    core = device.get("core")
    if core is None and spec is not None:
        core = spec.get("core")
    if core is None:
        return "smart" if kind in GATEWAY_KINDS else "standard"
    if core not in VALID_CORES:
        raise ValueError(f"Invalid core '{core}': expected one of {VALID_CORES}")
    return str(core)


def resolve_merged_list(
    spec: dict[str, Any],
    device: dict[str, Any],
    key: str,
    *,
    device_first: bool = False,
) -> list[str]:
    """Inherit a shared top-level string list, merging device entries or clearing with []/null."""
    shared_raw = spec.get(key)
    if shared_raw is None:
        shared: list[str] = []
    elif isinstance(shared_raw, list):
        shared = [str(x) for x in shared_raw]
    else:
        raise ValueError(f"Top-level '{key}' must be a list")

    if key not in device:
        return list(dict.fromkeys(shared))

    dev_raw = device[key]
    if dev_raw is None or dev_raw == []:
        return []
    if not isinstance(dev_raw, list):
        raise ValueError(f"Device '{key}' must be a list or null")
    dev_items = [str(x) for x in dev_raw]
    merged = [*dev_items, *shared] if device_first else [*shared, *dev_items]
    return list(dict.fromkeys(merged))


def region_group_name(key: str) -> str:
    return REGION_GROUP_NAMES.get(key, f"{key.upper()}优选")


def resolve_regions(spec: dict[str, Any], device: dict[str, Any]) -> list[str]:
    raw = device["regions"] if "regions" in device else spec.get("regions", [])
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("'regions' must be a list of region keys")
    return list(dict.fromkeys(str(r) for r in raw))


def normalize_services(raw: Any, context: str) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, list):
        result: dict[str, Any] = {}
        for item in raw:
            if not isinstance(item, str):
                raise ValueError(f"{context}: service list entries must be strings")
            result[item] = True
        return result
    if isinstance(raw, dict):
        return copy.deepcopy(raw)
    raise ValueError(f"{context}: 'services' must be a mapping, list, or null")


def resolve_services(spec: dict[str, Any], device: dict[str, Any]) -> dict[str, dict[str, Any]]:
    shared = normalize_services(spec.get("services"), "spec")
    if "services" in device:
        dev_raw = device["services"]
        if dev_raw is None or dev_raw == {} or dev_raw == []:
            merged: dict[str, Any] = {}
        elif isinstance(dev_raw, list):
            merged = normalize_services(dev_raw, "device")
        elif isinstance(dev_raw, dict):
            merged = deep_merge(shared, dev_raw)
        else:
            raise ValueError("device 'services' must be a mapping, list, or null")
    else:
        merged = shared

    resolved: dict[str, dict[str, Any]] = {}
    for key, val in merged.items():
        if val is False or val is None:
            continue
        if key not in SERVICE_SPECS:
            raise ValueError(
                f"Unknown service '{key}'. Supported: {', '.join(sorted(SERVICE_SPECS))}"
            )
        if val is True:
            resolved[key] = {}
        elif isinstance(val, dict):
            resolved[key] = copy.deepcopy(val)
        else:
            raise ValueError(f"Service '{key}' must be true, false, null, or a mapping")
    return resolved


def resolve_fixed_egress(spec: dict[str, Any], device: dict[str, Any]) -> list[dict[str, Any]]:
    raw = device["fixed-egress"] if "fixed-egress" in device else spec.get("fixed-egress", [])
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("'fixed-egress' must be a list of mappings")
    for idx, item in enumerate(raw):
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError(f"fixed-egress[{idx}] must be a mapping with a non-empty 'name'")
    return copy.deepcopy(raw)


def resolve_extra_proxy_groups(spec: dict[str, Any], device: dict[str, Any]) -> list[dict[str, Any]]:
    raw = (
        device["extra-proxy-groups"]
        if "extra-proxy-groups" in device
        else spec.get("extra-proxy-groups", [])
    )
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("'extra-proxy-groups' must be a list of Mihomo proxy-group mappings")
    for idx, item in enumerate(raw):
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError(f"extra-proxy-groups[{idx}] must be a mapping with a non-empty 'name'")
    return copy.deepcopy(raw)


def resolve_provider_refs(
    refs: list[str],
    roles: dict[str, list[str]],
    providers: dict[str, Any],
    context: str,
) -> list[str]:
    resolved: list[str] = []
    for ref in refs:
        if ref in ("automatic", "manual", "reserve"):
            resolved.extend(roles.get(ref, []))
        elif ref in providers:
            resolved.append(ref)
        else:
            raise ValueError(f"{context}: unknown provider or role '{ref}'")
    return list(dict.fromkeys(resolved))


def resolve_filter_value(raw_filter: Any, region_filters: dict[str, str]) -> str | None:
    if raw_filter is None or raw_filter is False or raw_filter == "":
        return None
    val = str(raw_filter)
    return region_filters.get(val, val)


def validate_extra_groups(
    extra_groups: list[dict[str, Any]],
    existing_names: set[str],
    no_probe_only: set[str],
    context: str,
) -> None:
    seen = set(existing_names)
    for g in extra_groups:
        name = str(g["name"])
        if name in seen:
            raise ValueError(f"{context}: duplicate proxy-group name '{name}' in extra-proxy-groups")
        seen.add(name)

        g_type = str(g.get("type", ""))
        triggers_probe = g_type in AUTO_PROBE_GROUP_TYPES or "url" in g or "interval" in g
        if triggers_probe and no_probe_only:
            if g.get("include-all") or g.get("include-all-providers"):
                raise ValueError(
                    f"{context}: extra-proxy-groups '{name}' cannot use include-all/include-all-providers "
                    f"with auto-probe settings while manual/reserve-only providers exist: "
                    f"{', '.join(sorted(no_probe_only))}"
                )
            used = g.get("use", [])
            if isinstance(used, list):
                leaked = [p for p in used if p in no_probe_only]
                if leaked:
                    raise ValueError(
                        f"{context}: extra-proxy-groups '{name}' cannot reference manual/reserve-only "
                        f"provider(s) {', '.join(leaked)} in an auto-probing group"
                    )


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
        if members is None:
            members = []
        if not isinstance(members, list):
            raise ValueError(f"roles.{role_name} must be a list")
        for p_name in members:
            if p_name not in providers:
                raise ValueError(f"roles.{role_name} references unknown provider '{p_name}'")

    auto_set = set(roles.get("automatic") or [])
    manual_set = set(roles.get("manual") or [])
    reserve_set = set(roles.get("reserve") or [])

    if not auto_set and not manual_set:
        raise ValueError(
            "At least one provider must be assigned to roles.automatic or roles.manual "
            "(roles.reserve is not silently promoted to main proxy)"
        )

    no_probe_only = (manual_set | reserve_set) - auto_set
    for p_name in sorted(no_probe_only):
        hc = providers[p_name].get("health-check", {})
        if isinstance(hc, dict) and hc.get("enable", False):
            raise ValueError(
                f"Provider '{p_name}' is in manual/reserve-only role and must set health-check.enable: false"
            )

    devices = spec.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ValueError("Device spec must define a non-empty 'devices' mapping")

    base = load_yaml(ROOT / "base.yaml")
    region_filters = deep_merge(base.get("region-filters", {}), spec.get("region-filters", {}))

    if "core" in spec and spec["core"] is not None and spec["core"] not in VALID_CORES:
        raise ValueError(f"Invalid top-level core '{spec['core']}': expected one of {VALID_CORES}")

    for dev_name, dev_cfg in devices.items():
        if not isinstance(dev_cfg, dict):
            raise ValueError(f"Device '{dev_name}' must be a YAML mapping")
        dev_providers = dev_cfg.get("proxy-providers")
        if dev_providers is not None:
            if not isinstance(dev_providers, dict):
                raise ValueError(f"Device '{dev_name}' proxy-providers must be a YAML mapping")
            for p_name, p_override in dev_providers.items():
                if p_name not in providers:
                    raise ValueError(
                        f"Device '{dev_name}' proxy-providers references unknown provider '{p_name}'"
                    )
                if not isinstance(p_override, dict):
                    raise ValueError(
                        f"Device '{dev_name}' proxy-providers.{p_name} must be a YAML mapping"
                    )
                if p_name in no_probe_only:
                    hc = p_override.get("health-check", {})
                    if isinstance(hc, dict) and hc.get("enable", False):
                        raise ValueError(
                            f"Device '{dev_name}' cannot enable health-check on manual/reserve-only provider '{p_name}'"
                        )
        kind = dev_cfg.get("kind")
        if kind not in VALID_KINDS:
            raise ValueError(f"Device '{dev_name}' has invalid kind '{kind}'")
        core = resolve_core(kind, dev_cfg, spec)
        resolve_merged_list(spec, dev_cfg, "extra-rules")
        resolve_merged_list(spec, dev_cfg, "extra-fake-ip-filter")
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

        regions = resolve_regions(spec, dev_cfg)
        for r_key in regions:
            if r_key not in region_filters:
                raise ValueError(
                    f"Device '{dev_name}' references unknown region '{r_key}' in regions"
                )
        services = resolve_services(spec, dev_cfg)
        for svc_key, svc_cfg in services.items():
            if "use" in svc_cfg:
                if not isinstance(svc_cfg["use"], list):
                    raise ValueError(f"Device '{dev_name}' service '{svc_key}'.use must be a list")
                resolve_provider_refs(
                    svc_cfg["use"], roles, providers, f"Device '{dev_name}' service '{svc_key}'"
                )

        fixed = resolve_fixed_egress(spec, dev_cfg)
        seen_ports: set[int] = set()
        seen_fixed_names: set[str] = set()
        native_ports = {
            int(dev_cfg[k])
            for k in NATIVE_PORT_KEYS
            if isinstance(dev_cfg.get(k), int) and not isinstance(dev_cfg.get(k), bool)
        }
        for item in fixed:
            fname = str(item["name"])
            if fname in seen_fixed_names:
                raise ValueError(f"Device '{dev_name}' duplicate fixed-egress name '{fname}'")
            seen_fixed_names.add(fname)
            if "port" in item and item["port"] is not None:
                port = item["port"]
                if not isinstance(port, int) or isinstance(port, bool) or not (1 <= port <= 65535):
                    raise ValueError(
                        f"Device '{dev_name}' fixed-egress '{fname}' invalid port {port!r}"
                    )
                if port in seen_ports:
                    raise ValueError(f"Device '{dev_name}' duplicate fixed-egress port {port}")
                if port in native_ports:
                    raise ValueError(
                        f"Device '{dev_name}' fixed-egress '{fname}' port {port} conflicts with native proxy port"
                    )
                seen_ports.add(port)
            if "use" in item:
                if not isinstance(item["use"], list):
                    raise ValueError(
                        f"Device '{dev_name}' fixed-egress '{fname}'.use must be a list"
                    )
                resolve_provider_refs(
                    item["use"], roles, providers, f"Device '{dev_name}' fixed-egress '{fname}'"
                )

        extra_groups = resolve_extra_proxy_groups(spec, dev_cfg)
        validate_extra_groups(extra_groups, set(), no_probe_only, f"Device '{dev_name}'")


def lint_spec(spec: dict[str, Any]) -> list[str]:
    """Return non-fatal hygiene warnings for redundant spec entries."""
    warnings: list[str] = []

    for dev_name, dev_cfg in (spec.get("devices") or {}).items():
        if not isinstance(dev_cfg, dict):
            continue

        extra_rules = resolve_merged_list(spec, dev_cfg, "extra-rules", device_first=True)
        if any(r.strip() == "RULE-SET,ads,REJECT" for r in extra_rules):
            warnings.append(
                f"Device '{dev_name}': 'RULE-SET,ads,REJECT' in extra-rules can use "
                f"'enable-ads-rule: true' instead (canonical ads section runs right after "
                f"extra-rules and before service rules)"
            )

        tun = dev_cfg.get("tun")
        excludes = tun.get("route-exclude-address") if isinstance(tun, dict) else None
        if isinstance(excludes, list):
            parsed: list[tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network]] = []
            for raw_cidr in excludes:
                try:
                    parsed.append((str(raw_cidr), ipaddress.ip_network(str(raw_cidr), strict=False)))
                except ValueError:
                    continue
            for i, (raw_a, net_a) in enumerate(parsed):
                for j, (raw_b, net_b) in enumerate(parsed):
                    if i == j or net_a.version != net_b.version:
                        continue
                    if net_a != net_b and net_a.subnet_of(net_b):
                        warnings.append(
                            f"Device '{dev_name}': tun.route-exclude-address entry '{raw_a}' "
                            f"is redundant (already covered by '{raw_b}')"
                        )
                        break

        controller = dev_cfg.get("external-controller")
        if isinstance(controller, str) and controller.strip():
            host = controller.strip().rsplit(":", 1)[0].strip("[]").lower()
            is_loopback = host in ("127.0.0.1", "localhost", "::1")
            effective_secret = dev_cfg["secret"] if "secret" in dev_cfg else spec.get("secret")
            has_secret = bool(effective_secret)
            if not is_loopback and not has_secret:
                warnings.append(
                    f"Device '{dev_name}': external-controller '{controller}' listens beyond "
                    f"loopback without a 'secret' (set secret in devices.local.yaml or inject on target)"
                )
    return warnings


def build_groups_and_routing(
    base: dict[str, Any],
    profile: dict[str, Any],
    spec: dict[str, Any],
    device: dict[str, Any],
    core: str,
    dev_name: str,
) -> tuple[list[dict[str, Any]], list[str], dict[str, list[str]], list[dict[str, Any]]]:
    providers = spec.get("providers", {})
    roles = {
        k: list(spec.get("roles", {}).get(k) or [])
        for k in ("automatic", "manual", "reserve")
    }
    auto_providers = roles["automatic"]
    manual_providers = roles["manual"]
    reserve_providers = roles["reserve"]
    manual_and_reserve = list(dict.fromkeys(manual_providers + reserve_providers))
    no_probe_only = (set(manual_providers) | set(reserve_providers)) - set(auto_providers)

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

    defaults = deep_merge(base_defaults, device.get("region-group-defaults", {}))
    default_selected = deep_merge(
        spec.get("default-selected", {}) or {},
        device.get("default-selected", {}) or {},
    )

    def apply_default_selected(group: dict[str, Any], explicit: str | None = None) -> dict[str, Any]:
        selected = explicit or default_selected.get(group["name"])
        if selected:
            group["default-selected"] = selected
        return group

    regions = resolve_regions(spec, device)
    services = resolve_services(spec, device)
    fixed_egress = resolve_fixed_egress(spec, device)
    extra_groups = resolve_extra_proxy_groups(spec, device)

    # Hidden auto region groups exist ONLY when automatic pool is non-empty
    active_region_names: list[str] = []
    hidden_region_groups: list[dict[str, Any]] = []
    if auto_providers:
        hidden_region_groups.append(
            {
                "name": "全网优选",
                **copy.deepcopy(defaults),
                "hidden": True,
                "use": auto_providers,
                "empty-fallback": "REJECT",
            }
        )
        for r_key in regions:
            r_name = region_group_name(r_key)
            active_region_names.append(r_name)
            hidden_region_groups.append(
                {
                    "name": r_name,
                    **copy.deepcopy(defaults),
                    "hidden": True,
                    "use": auto_providers,
                    "filter": region_filters[r_key],
                    "empty-fallback": "REJECT",
                }
            )

    # 1. Primary visible group: 国外流量
    groups: list[dict[str, Any]] = []
    if auto_providers:
        main_group: dict[str, Any] = {
            "name": "国外流量",
            "type": "select",
            "proxies": ["全网优选", *active_region_names, "DIRECT"],
        }
        if manual_and_reserve:
            main_group["use"] = manual_and_reserve
    else:
        main_group = {
            "name": "国外流量",
            "type": "select",
            "use": manual_and_reserve,
            "empty-fallback": "REJECT",
        }
    groups.append(apply_default_selected(main_group))

    # 2. On-demand visible service groups & optional hidden AI fallback groups
    hidden_fallback_groups: list[dict[str, Any]] = []
    service_targets: dict[str, str] = {}
    service_udp_guards: dict[str, bool] = {}
    service_dns_enabled: dict[str, bool] = {}

    def available_region_choices(preferred_keys: list[str]) -> list[str]:
        choices = [region_group_name(k) for k in preferred_keys if k in regions and auto_providers]
        if not choices and auto_providers:
            choices = [*active_region_names, "全网优选"]
        return list(dict.fromkeys(choices))

    service_order = ("claude", "google", "openai", "ai-general", "ai", "youtube", "tiktok")
    for svc_key in service_order:
        if svc_key not in services:
            continue
        svc_cfg = services[svc_key]
        meta = SERVICE_SPECS[svc_key]

        service_udp_guards[svc_key] = bool(svc_cfg.get("udp-guard", meta["default_udp_guard"]))
        service_dns_enabled[svc_key] = bool(svc_cfg.get("dns", meta["default_dns"]))

        # Target-only binding (e.g. youtube: { target: 香港优选 } or binding to extra-proxy-groups)
        if svc_cfg.get("target"):
            service_targets[svc_key] = str(svc_cfg["target"])
            continue

        group_name = str(svc_cfg.get("name") or meta["default_name"])
        service_targets[svc_key] = group_name

        proxies_list: list[str] = []
        auto_fb_cfg = svc_cfg.get("auto-fallback")
        if auto_fb_cfg and auto_providers and "fallback_name" in meta:
            fb_dict = auto_fb_cfg if isinstance(auto_fb_cfg, dict) else {}
            fb_name = str(fb_dict.get("name") or meta["fallback_name"])
            fb_filter = resolve_filter_value(
                fb_dict.get("filter", meta.get("fallback_filter")), region_filters
            )
            fb_group: dict[str, Any] = {
                "name": fb_name,
                "type": "fallback",
                "hidden": True,
                "use": auto_providers,
                "url": str(fb_dict.get("url") or meta["fallback_url"]),
                "interval": int(fb_dict.get("interval", 300)),
                "timeout": int(fb_dict.get("timeout", meta["fallback_timeout"])),
                "max-failed-times": int(fb_dict.get("max-failed-times", 2)),
                "expected-status": str(
                    fb_dict.get("expected-status", meta["fallback_expected_status"])
                ),
                "lazy": True,
                "empty-fallback": "REJECT",
            }
            if fb_filter:
                fb_group["filter"] = fb_filter
            hidden_fallback_groups.append(fb_group)
            proxies_list.append(fb_name)

        if "proxies" in svc_cfg:
            if svc_cfg["proxies"]:
                proxies_list.extend(str(p) for p in svc_cfg["proxies"])
        elif "use" not in svc_cfg and auto_providers and not meta["prefer_manual_only"]:
            if svc_key == "google":
                proxies_list.extend(available_region_choices(["us", "jp", "sg", "tw", "hk"]))
            elif svc_key == "openai":
                proxies_list.extend(available_region_choices(["jp", "sg", "us", "tw"]))
            elif svc_key in ("ai-general", "ai"):
                proxies_list.extend(available_region_choices(["jp", "sg", "us", "tw"]))
                if "全网优选" not in proxies_list:
                    proxies_list.append("全网优选")
            elif svc_key in ("youtube", "tiktok"):
                proxies_list.extend(available_region_choices(["hk", "tw", "jp", "sg", "us"]))
                if "全网优选" not in proxies_list:
                    proxies_list.append("全网优选")
        proxies_list = list(dict.fromkeys(proxies_list))

        if "use" in svc_cfg:
            use_list = resolve_provider_refs(
                svc_cfg["use"], roles, providers, f"Device '{dev_name}' service '{svc_key}'"
            )
        else:
            use_list = manual_providers if manual_providers else auto_providers

        # Never implicitly filter nodes by region regex on visible select groups;
        # only apply `filter` when explicitly configured by the user/agent.
        svc_filter = (
            resolve_filter_value(svc_cfg["filter"], region_filters)
            if "filter" in svc_cfg
            else None
        )

        svc_group: dict[str, Any] = {
            "name": group_name,
            "type": "select",
        }
        if proxies_list:
            svc_group["proxies"] = proxies_list
        if use_list:
            svc_group["use"] = use_list
        if svc_filter and use_list:
            svc_group["filter"] = svc_filter
        svc_group["empty-fallback"] = str(svc_cfg.get("empty-fallback", "REJECT"))

        groups.append(apply_default_selected(svc_group, svc_cfg.get("selected")))

    # 3. Opt-in fixed-egress visible groups & listeners
    listeners: list[dict[str, Any]] = []
    for item in fixed_egress:
        fname = str(item["name"])
        if "use" in item:
            f_use = resolve_provider_refs(
                item["use"], roles, providers, f"Device '{dev_name}' fixed-egress '{fname}'"
            )
        else:
            f_use = manual_and_reserve if manual_and_reserve else auto_providers
        f_filter = resolve_filter_value(item.get("filter"), region_filters)

        fg: dict[str, Any] = {
            "name": fname,
            "type": "select",
            "use": f_use,
            "empty-fallback": str(item.get("empty-fallback", "REJECT")),
        }
        if f_filter:
            fg["filter"] = f_filter
        groups.append(apply_default_selected(fg, item.get("selected")))

        if item.get("port") is not None:
            port = int(item["port"])
            listeners.append(
                {
                    "name": str(item.get("listener-name") or f"fixed-{port}"),
                    "type": str(item.get("type", "mixed")),
                    "port": port,
                    "listen": str(item.get("listen", "127.0.0.1")),
                    "proxy": fname,
                }
            )

    # 4. Append hidden groups & validated native extra-proxy-groups
    groups.extend(hidden_region_groups)
    groups.extend(hidden_fallback_groups)

    existing_names = {str(g["name"]) for g in groups}
    validate_extra_groups(extra_groups, existing_names, no_probe_only, f"Device '{dev_name}'")
    groups.extend(extra_groups)

    all_group_names = {str(g["name"]) for g in groups} | {"DIRECT", "REJECT"}
    for svc_key, t_name in service_targets.items():
        if t_name not in all_group_names:
            raise ValueError(
                f"Device '{dev_name}' service '{svc_key}' references unknown target group '{t_name}'"
            )

    # 5. Single ordered source of truth for service rules, UDP guards, and DNS policies.
    # Each entry: (rule_set, target, udp_guard, dns_enabled)
    def pick_target(primary: str, fallback_key: str | None = None) -> tuple[str, bool, bool]:
        if primary in service_targets:
            return (
                service_targets[primary],
                service_udp_guards[primary],
                service_dns_enabled[primary],
            )
        if fallback_key and fallback_key in service_targets:
            return (
                service_targets[fallback_key],
                service_udp_guards[fallback_key],
                service_dns_enabled[fallback_key],
            )
        return ("国外流量", True, bool(SERVICE_SPECS[primary]["default_dns"]))

    openai_t, openai_udp, openai_dns = pick_target("openai", "ai")
    google_t, google_udp, google_dns = pick_target("google")
    claude_t, claude_udp, claude_dns = pick_target("claude", "ai")
    ai_gen_t, ai_gen_udp, ai_gen_dns = pick_target("ai-general", "ai")

    ordered_bindings: list[tuple[str, str, bool, bool]] = [
        ("openai", openai_t, openai_udp, openai_dns),
        ("google-cn", "DIRECT", False, False),
    ]
    if "youtube" in service_targets:
        yt_t = service_targets["youtube"]
        ordered_bindings.append(("youtube", yt_t, service_udp_guards["youtube"], service_dns_enabled["youtube"]))
    elif "google" in service_targets:
        # Keep YouTube on 国外流量 (both rule & DNS) before Google so google.mrs does not swallow YouTube.
        ordered_bindings.append(("youtube", "国外流量", False, True))

    ordered_bindings.extend(
        [
            ("google", google_t, google_udp, google_dns),
            ("anthropic", claude_t, claude_udp, claude_dns),
            ("ai-non-cn", ai_gen_t, ai_gen_udp, ai_gen_dns),
        ]
    )
    if "tiktok" in service_targets:
        tt_t = service_targets["tiktok"]
        ordered_bindings.append(("tiktok", tt_t, service_udp_guards["tiktok"], service_dns_enabled["tiktok"]))

    # 6. Emit rules and ordered DNS policies from the same bindings.
    # Emit a DNS entry whenever a binding's target differs from `国外流量` OR when a
    # subsequent DNS-enabled binding uses a different target (preventing overlapping
    # rulesets such as google vs ai-non-cn or youtube vs google from diverging).
    # When all services inherit `国外流量` (e.g. `services: {}`), no proxied service DNS
    # entries are emitted—Fake-IP traffic resolves remotely on the proxy while any local
    # fallback lookup uses the profile's default `nameserver` (direct domestic DoH).
    sections = base.get("rule-sections", {})
    rules: list[str] = []
    rules.extend(sections.get("local", []))
    rules.extend(resolve_merged_list(spec, device, "extra-rules", device_first=True))

    enable_ads = device.get("enable-ads-rule", profile.get("enable-ads-rule", False))
    if enable_ads:
        rules.extend(sections.get("ads", []))

    profile_dns = profile.get("dns") if isinstance(profile.get("dns"), dict) else {}
    domestic_dns = copy.deepcopy(
        profile_dns.get("direct-nameserver")
        or (profile_dns.get("nameserver-policy") or {}).get("rule-set:google-cn")
        or ["https://dns.alidns.com/dns-query#DIRECT", "https://doh.pub/dns-query#DIRECT"]
    )

    service_dns_policies: dict[str, list[str]] = {}
    for idx, (rule_set, target, udp_guard, dns_enabled) in enumerate(ordered_bindings):
        rules.append(f"RULE-SET,{rule_set},{target}")
        if udp_guard:
            rules.append(f"AND,((RULE-SET,{rule_set}),(NETWORK,UDP)),REJECT")
        if not dns_enabled:
            continue
        later_diverges = any(
            later_dns and later_target != target
            for _, later_target, _, later_dns in ordered_bindings[idx + 1 :]
        )
        if target == "DIRECT":
            service_dns_policies[f"rule-set:{rule_set}"] = copy.deepcopy(domestic_dns)
        elif target != "国外流量" or later_diverges:
            service_dns_policies[f"rule-set:{rule_set}"] = [
                f"https://1.1.1.1/dns-query#{target}",
                f"https://1.0.0.1/dns-query#{target}",
            ]

    direct_rules = list(sections.get("direct", []))
    if device.get("cn-ip-no-resolve", False):
        direct_rules = [
            f"{r},no-resolve" if r == "RULE-SET,cn-ip,DIRECT" else r
            for r in direct_rules
        ]
    rules.extend(direct_rules)
    rules.extend(sections.get("final", []))

    return groups, rules, service_dns_policies, listeners


def merge_ordered_dns_policy(
    profile_policy: dict[str, Any],
    service_policies: dict[str, list[str]],
    device_policy: dict[str, Any],
) -> dict[str, Any]:
    """Assemble dns.nameserver-policy in semantic order:
    local/private -> google-cn -> service policies -> domestic bulk sets -> extra device overrides.
    Explicit device overrides always win for matching keys.
    """
    ordered: dict[str, Any] = {}

    for leading_key in ("rule-set:private", "rule-set:google-cn"):
        if leading_key in device_policy:
            ordered[leading_key] = copy.deepcopy(device_policy[leading_key])
        elif leading_key in profile_policy:
            ordered[leading_key] = copy.deepcopy(profile_policy[leading_key])

    for svc_key, svc_servers in service_policies.items():
        if svc_key in device_policy:
            ordered[svc_key] = copy.deepcopy(device_policy[svc_key])
        else:
            ordered[svc_key] = copy.deepcopy(svc_servers)

    for prof_key, prof_servers in profile_policy.items():
        if prof_key not in ordered:
            ordered[prof_key] = copy.deepcopy(device_policy.get(prof_key, prof_servers))

    for dev_key, dev_servers in device_policy.items():
        if dev_key not in ordered:
            ordered[dev_key] = copy.deepcopy(dev_servers)

    return ordered


def add_route_override_slots(config: dict[str, Any], device: dict[str, Any], local_rules: list[str], device_name: str) -> dict[str, Any] | None:
    """Opt-in isolated selectors and file-provider slots; never touch live slot data."""
    if "route-overrides" not in device:
        return None
    options = device["route-overrides"]
    if not isinstance(options, dict) or set(options) - {"provider-slots", "static-slots"}:
        raise ValueError("invalid route-overrides mapping")
    provider_count = options.get("provider-slots", 2)
    static_count = options.get("static-slots", 2)
    if any(type(n) is not int or n < 0 for n in (provider_count, static_count)):
        raise ValueError("route-overrides slot counts must be nonnegative integers")
    providers = config["proxy-providers"]
    if not 1 <= provider_count * len(providers) + static_count <= 32:
        raise ValueError("route-overrides must reserve 1–32 slots in total")
    raw_controller = config.get("external-controller")
    try:
        host, port = raw_controller.rsplit(":", 1)
        address = ipaddress.ip_address(host.strip("[]"))
        if not address.is_loopback or not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise ValueError
        if raw_controller != (f"[{host.strip('[]')}]:{port}" if address.version == 6 else f"{host}:{port}"):
            raise ValueError
    except (ValueError, AttributeError):
        raise ValueError("route-overrides requires a numeric loopback HTTP controller") from None
    if config.get("external-controller-tls") or config.get("external-controller-unix") or config.get("external-controller-pipe"):
        raise ValueError("route-overrides currently requires only the normal loopback HTTP controller")
    nodes = [p["name"] for p in config.get("proxies", [])]
    if any(not isinstance(n, str) or not n for n in nodes):
        raise ValueError("route-overrides requires named static proxies")
    nodes = list(dict.fromkeys(["DIRECT", *nodes]))
    group_names = {g["name"] for g in config["proxy-groups"]} | set(nodes) | {"REJECT", "REJECT-DROP", "PASS", "COMPATIBLE", "GLOBAL"}
    rule_providers = config.setdefault("rule-providers", {})
    slots = []
    rules = []
    for provider, count in [(None, static_count), *[(p, provider_count) for p in sorted(providers)]]:
        prefix = "static" if provider is None else "p-" + hashlib.sha256(provider.encode()).hexdigest()[:16]
        for index in range(1, count + 1):
            slot_id = f"{prefix}-{index}"
            group = f"zashboard-route-{slot_id}"
            if group in group_names or group in rule_providers:
                raise ValueError("route-overrides generated slot name conflicts with an existing resource")
            group_names.add(group)
            file = f"slots/{slot_id}.yaml"
            selector = {"name": group, "type": "select", "hidden": True, "empty-fallback": "REJECT"}
            slot = {"id": slot_id, "provider": provider, "group": group, "ruleProvider": group, "file": file}
            if provider is None:
                selector["proxies"] = ["REJECT", *[n for n in nodes if n != "REJECT"]]
                slot["staticNodes"] = [n for n in nodes if n not in {"REJECT", "REJECT-DROP", "PASS", "COMPATIBLE", "GLOBAL"}]
            else:
                selector["proxies"] = ["REJECT"]
                selector["use"] = [provider]
            config["proxy-groups"].append(selector)
            rule_providers[group] = {"type": "file", "behavior": "classical", "format": "yaml", "path": f"./route-overrides/{file}"}
            rules.append(f"RULE-SET,{group},{group}")
            slots.append(slot)
    if config["rules"][:len(local_rules)] != local_rules:
        raise ValueError("route-overrides local-rule priority invariant not satisfied")
    config["rules"][len(local_rules):len(local_rules)] = rules
    return {"schemaVersion": 1, "device": device_name, "controller": f"http://{raw_controller}", "slots": slots}


def render_device(device_name: str, spec: dict[str, Any], *, route_manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    validate_spec(spec)
    devices = spec.get("devices", {})
    if device_name not in devices:
        available = ", ".join(sorted(devices))
        raise SystemExit(f"Unknown device '{device_name}'. Available: {available}")

    device = copy.deepcopy(devices[device_name])
    kind = device.pop("kind")
    if kind not in VALID_KINDS:
        raise SystemExit(f"Invalid kind '{kind}' for device '{device_name}'")
    core = resolve_core(kind, device, spec)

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

    extra_fake_ip = resolve_merged_list(spec, device, "extra-fake-ip-filter")
    profile_dns_policy = copy.deepcopy(
        (profile.get("dns") or {}).get("nameserver-policy", {})
        if isinstance(profile.get("dns"), dict)
        else {}
    )
    device_dns_policy = copy.deepcopy(
        (device.get("dns") or {}).get("nameserver-policy", {})
        if isinstance(device.get("dns"), dict)
        else {}
    )
    device_overrides = {k: v for k, v in device.items() if k not in DEVICE_META_KEYS}
    device_provider_overrides = device_overrides.pop("proxy-providers", None)

    config = deep_merge(base_clean, profile_clean)
    config = deep_merge(config, device_overrides)

    if core == "smart" and "lgbm-auto-update" not in config:
        config["lgbm-auto-update"] = False
    elif core == "standard":
        for smart_top_key in SMART_ONLY_TOP_LEVEL_KEYS:
            config.pop(smart_top_key, None)

    if "secret" not in config and spec.get("secret"):
        config["secret"] = spec["secret"]

    if extra_fake_ip and isinstance(config.get("dns"), dict):
        flt = list(config["dns"].get("fake-ip-filter", []))
        for item in extra_fake_ip:
            if item not in flt:
                flt.append(item)
        config["dns"]["fake-ip-filter"] = flt

    groups, rules, service_dns_policies, fixed_listeners = build_groups_and_routing(
        base, profile, spec, device, core, device_name
    )

    if isinstance(config.get("dns"), dict):
        config["dns"]["nameserver-policy"] = merge_ordered_dns_policy(
            profile_dns_policy, service_dns_policies, device_dns_policy
        )

    if fixed_listeners:
        existing_listeners = list(config.get("listeners", []))
        used_ports = {int(x["port"]) for x in existing_listeners if "port" in x}
        for k in NATIVE_PORT_KEYS:
            if isinstance(config.get(k), int) and not isinstance(config.get(k), bool):
                used_ports.add(int(config[k]))
        for lst in fixed_listeners:
            if int(lst["port"]) in used_ports:
                raise ValueError(
                    f"Device '{device_name}' fixed-egress port {lst['port']} conflicts with an existing proxy/listener port"
                )
            used_ports.add(int(lst["port"]))
            existing_listeners.append(lst)
        config["listeners"] = existing_listeners

    merged_providers = copy.deepcopy(spec.get("providers", {}))
    if isinstance(device_provider_overrides, dict):
        merged_providers = deep_merge(merged_providers, device_provider_overrides)
    config["proxy-providers"] = merged_providers
    config["proxy-groups"] = groups
    config["rules"] = rules
    manifest = add_route_override_slots(config, device, base.get("rule-sections", {}).get("local", []), device_name)
    if route_manifest is not None and manifest is not None:
        route_manifest.update(manifest)
    return config


def write_config_atomic(out_path: Path, name: str, rendered: dict[str, Any]) -> str:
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
    write_text_atomic(out_path, content)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def write_text_atomic(out_path: Path, content: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{out_path.name}.", dir=out_path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp_path, out_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Mihomo YAML configs.")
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
    for warning in lint_spec(spec):
        print(f"[warn] {warning}", file=sys.stderr)
    targets = args.target or list(spec.get("devices", {}).keys())
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for name in targets:
        manifest: dict[str, Any] = {}
        rendered = render_device(name, spec, route_manifest=manifest)
        out_path = args.out_dir / f"{name}.yaml"
        digest = write_config_atomic(out_path, name, rendered)
        manifest_path = args.out_dir / f"{name}.routes.json"
        if manifest:
            manifest["renderedConfigSha256"] = digest
            write_text_atomic(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        elif manifest_path.is_file():
            manifest_path.unlink()  # Generated sidecar only; never touch deployed lease state.
        print(f"Rendered {out_path} (from {args.devices})")


if __name__ == "__main__":
    main()
