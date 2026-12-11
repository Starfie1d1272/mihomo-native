#!/usr/bin/env python3
"""Read-only Mihomo runtime snapshot helper (Python 3.10+ stdlib only)."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402

GROUP_TYPES = {"Selector", "URLTest", "Fallback", "LoadBalance", "Smart", "Relay"}


def _summarize_groups(proxies_payload: dict[str, Any], include_nodes: bool) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for name, info in (proxies_payload.get("proxies") or {}).items():
        if not isinstance(info, dict) or info.get("type") not in GROUP_TYPES:
            continue
        all_nodes = info.get("all") or []
        entry: dict[str, Any] = {
            "name": name,
            "type": info.get("type"),
            "now": info.get("now"),
            "all_count": len(all_nodes),
            "hidden": bool(info.get("hidden", False)),
            "alive": info.get("alive"),
        }
        if include_nodes:
            entry["all"] = all_nodes
        groups.append(entry)
    groups.sort(key=lambda item: item["name"])
    return groups


def _extract_provider_node(proxy: dict[str, Any]) -> dict[str, Any]:
    history = proxy.get("history")
    last_delay_ms = None
    last_delay_time = None
    if isinstance(history, list) and history and isinstance(history[-1], dict):
        last_delay_ms = history[-1].get("delay")
        last_delay_time = history[-1].get("time")
    entry: dict[str, Any] = {
        "name": proxy.get("name"),
        "type": proxy.get("type"),
        "alive": proxy.get("alive"),
        "last_delay_ms": last_delay_ms,
        "last_delay_time": last_delay_time,
    }
    extra = proxy.get("extra")
    if isinstance(extra, dict) and extra:
        extra_delays: dict[str, Any] = {}
        for test_url, meta in extra.items():
            if not isinstance(meta, dict):
                continue
            eh = meta.get("history")
            if isinstance(eh, list) and eh and isinstance(eh[-1], dict):
                extra_delays[str(test_url)] = {
                    "delay_ms": eh[-1].get("delay"),
                    "time": eh[-1].get("time"),
                }
        if extra_delays:
            entry["cached_url_delays"] = extra_delays
    return entry


def _summarize_providers(providers_payload: dict[str, Any], include_nodes: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name, info in (providers_payload.get("providers") or {}).items():
        if not isinstance(info, dict) or name == "default":
            continue
        vehicle_type = info.get("vehicleType")
        is_internal = vehicle_type == "Compatible"
        proxies = info.get("proxies") or []
        entry: dict[str, Any] = {
            "name": name,
            "vehicle_type": vehicle_type,
            "is_internal": is_internal,
            "proxy_count": len(proxies),
            "updated_at": info.get("updatedAt"),
        }
        sub = info.get("subscriptionInfo")
        if isinstance(sub, dict) and sub:
            entry["subscription_info"] = {
                k: sub.get(k) for k in ("Upload", "Download", "Total", "Expire") if k in sub
            }
        if include_nodes and not is_internal:
            entry["nodes"] = [_extract_provider_node(p) for p in proxies if isinstance(p, dict)]
        out.append(entry)
    out.sort(key=lambda item: (item["is_internal"], item["name"]))
    return out


def _normalize_smart_weights(weights_payload: dict[str, Any]) -> dict[str, Any]:
    if "weights" in weights_payload:
        raw_weights = weights_payload.get("weights") if isinstance(weights_payload.get("weights"), dict) else {}
    else:
        raw_weights = weights_payload
    raw_errors = weights_payload.get("errors") if isinstance(weights_payload.get("errors"), dict) else {}
    normalized: dict[str, Any] = {}
    for group_name, entries in raw_weights.items():
        if entries is None:
            normalized[str(group_name)] = []
        elif isinstance(entries, list):
            normalized[str(group_name)] = entries
        elif isinstance(entries, dict):
            normalized[str(group_name)] = {
                str(k): v for k, v in entries.items() if v is not None
            }
        else:
            normalized[str(group_name)] = entries
    return {
        "note": "Raw Smart selection preference weights, NOT verified traffic share or byte percentages.",
        "errors": raw_errors,
        "weights": normalized,
    }


def _summarize_connections(conn_payload: dict[str, Any]) -> dict[str, Any]:
    conns = conn_payload.get("connections") or []
    rule_counts: Counter[str] = Counter()
    chain_counts: Counter[str] = Counter()
    for conn in conns:
        if not isinstance(conn, dict):
            continue
        rule = conn.get("rule") or ""
        payload = conn.get("rulePayload") or ""
        rule_counts[f"{rule}({payload})" if payload else (rule or "UNKNOWN")] += 1
        chains = conn.get("chains") or []
        if chains:
            chain_counts[" -> ".join(str(c) for c in chains)] += 1
    return {
        "active_count": len(conns),
        "upload_total_bytes": conn_payload.get("uploadTotal"),
        "download_total_bytes": conn_payload.get("downloadTotal"),
        "top_rules": [{"rule": k, "count": v} for k, v in rule_counts.most_common(10)],
        "top_chains": [{"chain": k, "count": v} for k, v in chain_counts.most_common(10)],
    }


def _summarize_rules(rules_payload: dict[str, Any]) -> dict[str, Any]:
    rules = rules_payload.get("rules") or []
    type_counts: Counter[str] = Counter()
    target_counts: Counter[str] = Counter()
    compact_rules: list[str] = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        r_type = str(rule.get("type") or "UNKNOWN")
        r_payload = str(rule.get("payload") or "")
        r_proxy = str(rule.get("proxy") or "UNKNOWN")
        type_counts[r_type] += 1
        target_counts[r_proxy] += 1
        compact_rules.append(f"{r_type},{r_payload},{r_proxy}" if r_payload else f"{r_type},{r_proxy}")
    return {
        "total": len(rules),
        "by_type": dict(type_counts.most_common()),
        "top_targets": [{"target": k, "count": v} for k, v in target_counts.most_common(15)],
        "rules": compact_rules,
    }


def collect_snapshot(
    controller: str | None = None,
    secret_env: str | None = "MIHOMO_SECRET",
    config_path: str | None = None,
    timeout: float = 5.0,
    include_nodes: bool = False,
    include_rules: bool = False,
) -> dict[str, Any]:
    ctx = _common.resolve_controller(
        controller=controller, secret_env=secret_env, config_path=config_path
    )
    errors: dict[str, str] = {}
    if ctx.config_error:
        errors["config"] = ctx.config_error

    # Fail fast on unreachable or unauthorized controller to avoid cascading timeouts.
    ver_status, ver_data, ver_err = _common.controller_request(
        ctx.base_url, "GET", "/version", ctx.secret, timeout=timeout
    )
    if ver_status != 200:
        reason = "auth_failed" if ver_status in {401, 403} else "unreachable"
        errors["version"] = f"{reason}: {ver_err or f'HTTP {ver_status}'}"
        return {
            "controller": {
                "url": ctx.base_url,
                "reachable": False,
                "auth_failed": ver_status in {401, 403},
                "secret_used": bool(ctx.secret),
                "config_path": str(ctx.config_path) if ctx.config_path else None,
                "config_status": ctx.config_status,
            },
            "version": {"version": None, "meta": None, "is_smart": False},
            "configs": None,
            "listeners": ctx.listeners,
            "groups": [],
            "providers": [],
            "smart_weights": None,
            "connections_summary": None,
            "rules_summary": None,
            "errors": errors,
        }

    version_str = ver_data.get("version") if isinstance(ver_data, dict) else None
    is_smart = bool(version_str and "smart" in version_str.lower())

    _, cfg_data, cfg_err = _common.controller_request(ctx.base_url, "GET", "/configs", ctx.secret, timeout=timeout)
    if cfg_err:
        errors["configs"] = cfg_err

    _, prx_data, prx_err = _common.controller_request(ctx.base_url, "GET", "/proxies", ctx.secret, timeout=timeout)
    if prx_err:
        errors["proxies"] = prx_err

    _, prv_data, prv_err = _common.controller_request(ctx.base_url, "GET", "/providers/proxies", ctx.secret, timeout=timeout)
    if prv_err:
        errors["providers"] = prv_err

    smart_weights: dict[str, Any] | None = None
    if is_smart:
        w_status, w_data, w_err = _common.controller_request(ctx.base_url, "GET", "/group/weights", ctx.secret, timeout=timeout)
        if w_err and w_status != 404:
            errors["smart_weights"] = w_err
        elif isinstance(w_data, dict):
            smart_weights = _normalize_smart_weights(w_data)

    _, conn_data, conn_err = _common.controller_request(ctx.base_url, "GET", "/connections", ctx.secret, timeout=timeout)
    if conn_err:
        errors["connections"] = conn_err

    rules_summary: dict[str, Any] | None = None
    if include_rules:
        _, rules_data, rules_err = _common.controller_request(ctx.base_url, "GET", "/rules", ctx.secret, timeout=timeout)
        if rules_err:
            errors["rules"] = rules_err
        elif isinstance(rules_data, dict):
            rules_summary = _summarize_rules(rules_data)

    cfg_summary: dict[str, Any] | None = None
    if isinstance(cfg_data, dict):
        tun = cfg_data.get("tun") if isinstance(cfg_data.get("tun"), dict) else {}
        cfg_summary = {
            "mode": cfg_data.get("mode"),
            "port": cfg_data.get("port"),
            "socks_port": cfg_data.get("socks-port"),
            "mixed_port": cfg_data.get("mixed-port"),
            "allow_lan": cfg_data.get("allow-lan"),
            "ipv6": cfg_data.get("ipv6"),
            "tun_enable": tun.get("enable"),
            "tun_stack": tun.get("stack"),
        }

    return {
        "controller": {
            "url": ctx.base_url,
            "reachable": True,
            "auth_failed": False,
            "secret_used": bool(ctx.secret),
            "config_path": str(ctx.config_path) if ctx.config_path else None,
            "config_status": ctx.config_status,
        },
        "version": {
            "version": version_str,
            "meta": ver_data.get("meta") if isinstance(ver_data, dict) else None,
            "is_smart": is_smart,
        },
        "configs": cfg_summary,
        "listeners": ctx.listeners,
        "groups": _summarize_groups(prx_data, include_nodes) if isinstance(prx_data, dict) else [],
        "providers": _summarize_providers(prv_data, include_nodes) if isinstance(prv_data, dict) else [],
        "smart_weights": smart_weights,
        "connections_summary": _summarize_connections(conn_data) if isinstance(conn_data, dict) else None,
        "rules_summary": rules_summary,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only Mihomo runtime snapshot (zero mutations, zero healthchecks, no secret output)."
    )
    parser.add_argument("--controller", help="External Controller URL")
    parser.add_argument("--secret-env", default="MIHOMO_SECRET", help="Env var holding controller secret")
    parser.add_argument("--config", help="Optional local Mihomo config.yaml path")
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-request timeout seconds (default: 5.0)")
    parser.add_argument(
        "--include-nodes",
        action="store_true",
        help="Include full node lists per group and passive cached node metadata per subscription provider",
    )
    parser.add_argument(
        "--include-rules",
        action="store_true",
        help="Include /rules summary counts and ordered compact rule list",
    )
    parser.add_argument("--out", help="Write JSON output to file (mode 0600 on POSIX)")
    args = parser.parse_args(argv)

    result = collect_snapshot(
        controller=args.controller,
        secret_env=args.secret_env,
        config_path=args.config,
        timeout=args.timeout,
        include_nodes=args.include_nodes,
        include_rules=args.include_rules,
    )
    _common.write_json_output(result, args.out)
    return 0 if result["controller"]["reachable"] else 1


if __name__ == "__main__":
    sys.exit(main())
