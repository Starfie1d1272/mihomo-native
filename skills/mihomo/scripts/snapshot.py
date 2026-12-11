#!/usr/bin/env python3
"""Read-only Mihomo runtime snapshot helper (Python stdlib only).

Collects core version, runtime config summary, proxy groups, provider metadata,
Smart weights (raw preference scores, not traffic share), active connection
summary, and optional local config listener definitions in one deterministic
JSON output—without mutating state, running healthchecks, or printing secrets.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

GROUP_TYPES = {
    "Selector",
    "URLTest",
    "Fallback",
    "LoadBalance",
    "Smart",
    "Relay",
}

DEFAULT_CONFIG_CANDIDATES = (
    Path.home() / ".config" / "mihomo" / "config.yaml",
    Path("/etc/mihomo/config.yaml"),
    Path("/usr/local/etc/mihomo/config.yaml"),
    Path("/opt/homebrew/etc/mihomo/config.yaml"),
)


def _no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _normalize_controller(raw: str) -> str:
    value = raw.strip().strip("'\"")
    if not value:
        return "http://127.0.0.1:9090"
    if value.startswith(("http://", "https://")):
        return value.rstrip("/")
    if value.startswith(":"):
        return f"http://127.0.0.1{value}"
    return f"http://{value.rstrip('/')}"


def _parse_local_config_hints(config_path: Path) -> dict[str, Any]:
    """Extract non-secret controller/listener hints and secret locally."""
    hints: dict[str, Any] = {
        "controller": None,
        "secret": None,
        "listeners": [],
    }
    try:
        lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return hints

    in_listeners = False
    current_listener: dict[str, Any] | None = None

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not line.startswith((" ", "\t")):
            if in_listeners and current_listener:
                hints["listeners"].append(current_listener)
                current_listener = None
            in_listeners = stripped.startswith("listeners:")

            m_ctrl = re.match(r"^external-controller\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_ctrl:
                hints["controller"] = _normalize_controller(m_ctrl.group(1))
                continue

            m_sec = re.match(r"^secret\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_sec:
                val = m_sec.group(1).strip().strip("'\"")
                if val:
                    hints["secret"] = val
                continue
            continue

        if in_listeners:
            m_item = re.match(r"^\s*-\s*([A-Za-z0-9_-]+)\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_item:
                if current_listener:
                    hints["listeners"].append(current_listener)
                key = m_item.group(1)
                val = m_item.group(2).strip().strip("'\"")
                current_listener = {key: int(val) if key == "port" and val.isdigit() else val}
                continue
            m_kv = re.match(r"^\s+([A-Za-z0-9_-]+)\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_kv and current_listener is not None:
                key = m_kv.group(1)
                if key in {"name", "type", "port", "listen", "proxy"}:
                    val = m_kv.group(2).strip().strip("'\"")
                    current_listener[key] = int(val) if key == "port" and val.isdigit() else val

    if in_listeners and current_listener:
        hints["listeners"].append(current_listener)

    return hints


def _discover_config_path(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.is_file() else None
    env_cfg = os.environ.get("MIHOMO_CONFIG")
    if env_cfg:
        p = Path(env_cfg).expanduser()
        if p.is_file():
            return p
    for candidate in DEFAULT_CONFIG_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def _api_get_json(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    path: str,
    secret: str | None,
    timeout: float,
) -> tuple[int | None, Any, str | None]:
    headers = {"Accept": "application/json"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    req = urllib.request.Request(f"{base_url}{path}", headers=headers, method="GET")
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw) if raw else None, None
    except urllib.error.HTTPError as exc:
        return exc.code, None, f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return None, None, str(exc)


def _summarize_groups(proxies_payload: dict[str, Any], include_nodes: bool) -> list[dict[str, Any]]:
    proxies = proxies_payload.get("proxies") or {}
    groups: list[dict[str, Any]] = []
    for name, info in proxies.items():
        if not isinstance(info, dict):
            continue
        ptype = info.get("type")
        if ptype not in GROUP_TYPES:
            continue
        all_nodes = info.get("all") or []
        entry: dict[str, Any] = {
            "name": name,
            "type": ptype,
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


def _summarize_providers(providers_payload: dict[str, Any]) -> list[dict[str, Any]]:
    providers = providers_payload.get("providers") or {}
    out: list[dict[str, Any]] = []
    for name, info in providers.items():
        if not isinstance(info, dict) or name == "default":
            continue
        entry: dict[str, Any] = {
            "name": name,
            "vehicle_type": info.get("vehicleType"),
            "proxy_count": len(info.get("proxies") or []),
            "updated_at": info.get("updatedAt"),
        }
        sub = info.get("subscriptionInfo")
        if isinstance(sub, dict) and sub:
            entry["subscription_info"] = {
                k: sub.get(k)
                for k in ("Upload", "Download", "Total", "Expire")
                if k in sub
            }
        out.append(entry)
    out.sort(key=lambda item: item["name"])
    return out


def _summarize_connections(conn_payload: dict[str, Any]) -> dict[str, Any]:
    conns = conn_payload.get("connections") or []
    rule_counts: Counter[str] = Counter()
    chain_counts: Counter[str] = Counter()
    for conn in conns:
        if not isinstance(conn, dict):
            continue
        rule = conn.get("rule") or ""
        payload = conn.get("rulePayload") or ""
        rule_label = f"{rule}({payload})" if payload else (rule or "UNKNOWN")
        rule_counts[rule_label] += 1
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


def collect_snapshot(
    controller: str | None = None,
    secret: str | None = None,
    config_path: str | None = None,
    timeout: float = 5.0,
    include_nodes: bool = False,
) -> dict[str, Any]:
    resolved_config = _discover_config_path(config_path)
    hints = _parse_local_config_hints(resolved_config) if resolved_config else {
        "controller": None,
        "secret": None,
        "listeners": [],
    }

    base_url = _normalize_controller(
        controller or os.environ.get("MIHOMO_CONTROLLER") or hints["controller"] or "http://127.0.0.1:9090"
    )
    effective_secret = secret or os.environ.get("MIHOMO_SECRET") or hints["secret"]

    opener = _no_proxy_opener()
    errors: dict[str, str] = {}

    ver_status, ver_data, ver_err = _api_get_json(opener, base_url, "/version", effective_secret, timeout)
    if ver_err:
        errors["version"] = ver_err

    cfg_status, cfg_data, cfg_err = _api_get_json(opener, base_url, "/configs", effective_secret, timeout)
    if cfg_err:
        errors["configs"] = cfg_err

    prx_status, prx_data, prx_err = _api_get_json(opener, base_url, "/proxies", effective_secret, timeout)
    if prx_err:
        errors["proxies"] = prx_err

    prv_status, prv_data, prv_err = _api_get_json(opener, base_url, "/providers/proxies", effective_secret, timeout)
    if prv_err:
        errors["providers"] = prv_err

    w_status, w_data, w_err = _api_get_json(opener, base_url, "/group/weights", effective_secret, timeout)
    if w_err and w_status != 404:
        errors["smart_weights"] = w_err

    conn_status, conn_data, conn_err = _api_get_json(opener, base_url, "/connections", effective_secret, timeout)
    if conn_err:
        errors["connections"] = conn_err

    version_str = (ver_data or {}).get("version") if isinstance(ver_data, dict) else None
    is_smart = bool(version_str and "smart" in version_str.lower())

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

    smart_weights: dict[str, Any] | None = None
    if isinstance(w_data, dict):
        smart_weights = {
            "note": "Raw Smart selection preference weights, NOT verified traffic share or byte percentages.",
            "weights": w_data,
        }

    return {
        "controller": {
            "url": base_url,
            "reachable": ver_status == 200,
            "secret_used": bool(effective_secret),
            "config_path": str(resolved_config) if resolved_config else None,
        },
        "version": {
            "version": version_str,
            "meta": (ver_data or {}).get("meta") if isinstance(ver_data, dict) else None,
            "is_smart": is_smart,
        },
        "configs": cfg_summary,
        "listeners": hints["listeners"],
        "groups": _summarize_groups(prx_data, include_nodes) if isinstance(prx_data, dict) else [],
        "providers": _summarize_providers(prv_data) if isinstance(prv_data, dict) else [],
        "smart_weights": smart_weights,
        "connections_summary": _summarize_connections(conn_data) if isinstance(conn_data, dict) else None,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only Mihomo runtime snapshot (zero mutations, zero healthchecks, no secret output)."
    )
    parser.add_argument("--controller", help="External Controller URL (e.g. http://127.0.0.1:9090)")
    parser.add_argument("--secret-env", default="MIHOMO_SECRET", help="Environment variable holding controller secret")
    parser.add_argument("--config", help="Optional local Mihomo config.yaml path for controller/listener discovery")
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-request timeout in seconds (default: 5.0)")
    parser.add_argument("--include-nodes", action="store_true", help="Include full node lists inside each group")
    parser.add_argument("--out", help="Write JSON output to file instead of stdout")
    args = parser.parse_args(argv)

    secret = os.environ.get(args.secret_env) if args.secret_env else None
    result = collect_snapshot(
        controller=args.controller,
        secret=secret,
        config_path=args.config,
        timeout=args.timeout,
        include_nodes=args.include_nodes,
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0 if result["controller"]["reachable"] else 1


if __name__ == "__main__":
    sys.exit(main())
