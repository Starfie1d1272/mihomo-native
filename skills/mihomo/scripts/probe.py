#!/usr/bin/env python3
"""Safe, API-agnostic egress & IP-lookup helper for Mihomo (Python stdlib only).

Separates Stage 1 (exit IP identification over an isolated, explicitly
authorized channel) from Stage 2 (deduplicated direct IP intelligence queries)
so agents avoid mutating main proxy groups, forgetting node restoration,
truncating JSON responses, or fabricating scores.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

PROTECTED_MAIN_GROUPS = {
    "国外流量",
    "全网优选",
    "节点选择",
    "自动选择",
    "proxy",
    "global",
    "direct",
    "reject",
}

DEFAULT_EGRESS_URL = "https://api.ipquery.io/?format=json"
DEFAULT_UA = "mihomo-skill-probe/1.0"

DEFAULT_CONFIG_CANDIDATES = (
    Path.home() / ".config" / "mihomo" / "config.yaml",
    Path("/etc/mihomo/config.yaml"),
    Path("/usr/local/etc/mihomo/config.yaml"),
    Path("/opt/homebrew/etc/mihomo/config.yaml"),
)


def _no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _proxy_opener(proxy_url: str | None) -> urllib.request.OpenerDirector:
    if not proxy_url:
        return urllib.request.build_opener()
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    )


def _normalize_controller(raw: str) -> str:
    value = raw.strip().strip("'\"")
    if not value:
        return "http://127.0.0.1:9090"
    if value.startswith(("http://", "https://")):
        return value.rstrip("/")
    if value.startswith(":"):
        return f"http://127.0.0.1{value}"
    return f"http://{value.rstrip('/')}"


def _read_controller_hints(config_path: str | None) -> tuple[str | None, str | None]:
    candidates: list[Path] = []
    if config_path:
        candidates.append(Path(config_path).expanduser())
    else:
        env_cfg = os.environ.get("MIHOMO_CONFIG")
        if env_cfg:
            candidates.append(Path(env_cfg).expanduser())
        candidates.extend(DEFAULT_CONFIG_CANDIDATES)

    for path in candidates:
        if not path.is_file():
            continue
        ctrl = None
        secret = None
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith((" ", "\t")) or line.strip().startswith("#"):
                    continue
                m_ctrl = re.match(r"^external-controller\s*:\s*(.+?)(?:\s+#.*)?$", line)
                if m_ctrl:
                    ctrl = _normalize_controller(m_ctrl.group(1))
                m_sec = re.match(r"^secret\s*:\s*(.+?)(?:\s+#.*)?$", line)
                if m_sec:
                    val = m_sec.group(1).strip().strip("'\"")
                    if val:
                        secret = val
        except OSError:
            continue
        return ctrl, secret
    return None, None


def _controller_request(
    base_url: str,
    method: str,
    path: str,
    secret: str | None,
    payload: dict[str, Any] | None = None,
    timeout: float = 5.0,
) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    opener = _no_proxy_opener()
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return resp.status, json.loads(raw) if raw else None


def _is_protected_group(group: str) -> bool:
    return group.strip().lower() in PROTECTED_MAIN_GROUPS or group.strip() in PROTECTED_MAIN_GROUPS


def _valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _extract_ip(text: str, parsed_json: Any) -> str | None:
    if isinstance(parsed_json, dict):
        for key in ("ip", "query", "ip_address"):
            val = parsed_json.get(key)
            if isinstance(val, str) and _valid_ip(val.strip()):
                return val.strip()
        data = parsed_json.get("data")
        if isinstance(data, dict):
            for key in ("ip", "query", "ip_address"):
                val = data.get(key)
                if isinstance(val, str) and _valid_ip(val.strip()):
                    return val.strip()
    candidate = text.strip()
    if _valid_ip(candidate):
        return candidate
    return None


def _format_http_result(
    status: int,
    raw: str,
    elapsed_ms: float,
    err: str | None,
) -> dict[str, Any]:
    parsed = None
    json_valid = False
    try:
        parsed = json.loads(raw)
        json_valid = True
    except json.JSONDecodeError:
        parsed = None

    result: dict[str, Any] = {
        "ok": 200 <= status < 300,
        "status": status,
        "elapsed_ms": elapsed_ms,
        "json_valid": json_valid,
        "data": parsed,
        "error": err,
    }
    if not json_valid and raw:
        result["raw_preview"] = raw[:300]
    return result


def _http_get_full(
    url: str,
    proxy_url: str | None,
    timeout: float,
    user_agent: str,
) -> dict[str, Any]:
    """Fetch full response body without truncating valid JSON."""
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json, text/plain;q=0.9, */*;q=0.8", "User-Agent": user_agent},
        method="GET",
    )
    opener = _proxy_opener(proxy_url)
    started = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            return _format_http_result(resp.status, raw, elapsed_ms, None)
    except urllib.error.HTTPError as exc:
        elapsed_ms = round((time.monotonic() - started) * 1000, 1)
        raw = ""
        try:
            raw = exc.read().decode("utf-8", errors="replace")
        except OSError:
            pass
        return _format_http_result(exc.code, raw, elapsed_ms, f"HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        elapsed_ms = round((time.monotonic() - started) * 1000, 1)
        return {
            "ok": False,
            "status": None,
            "elapsed_ms": elapsed_ms,
            "json_valid": False,
            "data": None,
            "error": str(exc),
        }


def _deduplicate_ips(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_ip: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        ip = rec.get("exit_ip")
        label = rec.get("node") or rec.get("proxy") or "unknown"
        if ip:
            by_ip[ip].append(label)
    return [
        {"ip": ip, "count": len(labels), "nodes": labels}
        for ip, labels in sorted(by_ip.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]


def run_egress(args: argparse.Namespace) -> dict[str, Any]:
    if args.current_only:
        proxies = args.proxy or []
        if not proxies:
            raise ValueError("--current-only requires at least one --proxy URL")
        records: list[dict[str, Any]] = []
        for proxy_url in proxies:
            res = _http_get_full(args.url, proxy_url, args.timeout, args.user_agent)
            exit_ip = _extract_ip(res.get("raw_preview", ""), res.get("data"))
            records.append(
                {
                    "proxy": proxy_url,
                    "ok": res["ok"] and bool(exit_ip),
                    "status": res["status"],
                    "elapsed_ms": res["elapsed_ms"],
                    "exit_ip": exit_ip,
                    "error": res["error"],
                }
            )
        return {
            "mode": "current_only",
            "url": args.url,
            "results": records,
            "unique_ips": _deduplicate_ips(records),
        }

    if not args.group:
        raise ValueError("--group is required unless --current-only is set")
    if not args.proxy or len(args.proxy) != 1:
        raise ValueError("Specify exactly one isolated --proxy URL bound to --group")
    if _is_protected_group(args.group) and not args.allow_main_group:
        raise ValueError(
            f"Refusing to mutate protected main group '{args.group}'. "
            "Use an isolated fixed-egress group, or pass --allow-main-group only with explicit user approval."
        )

    cfg_ctrl, cfg_secret = _read_controller_hints(args.config)
    base_url = _normalize_controller(
        args.controller or os.environ.get("MIHOMO_CONTROLLER") or cfg_ctrl or "http://127.0.0.1:9090"
    )
    secret = (os.environ.get(args.secret_env) if args.secret_env else None) or cfg_secret

    _, proxies_data = _controller_request(base_url, "GET", "/proxies", secret, timeout=5.0)
    group_info = (proxies_data or {}).get("proxies", {}).get(args.group)
    if not isinstance(group_info, dict):
        raise ValueError(f"Group '{args.group}' not found on controller {base_url}")

    original_node = group_info.get("now")
    all_nodes: list[str] = list(group_info.get("all") or [])

    if args.nodes:
        requested = [n.strip() for n in args.nodes.split(",") if n.strip()]
        target_nodes = [n for n in requested if n in all_nodes]
    else:
        target_nodes = [n for n in all_nodes if n not in {"DIRECT", "REJECT"}]

    if args.match:
        pattern = re.compile(args.match)
        target_nodes = [n for n in target_nodes if pattern.search(n)]
    if args.limit and args.limit > 0:
        target_nodes = target_nodes[: args.limit]

    encoded_group = urllib.parse.quote(args.group, safe="")
    proxy_url = args.proxy[0]
    restored = False
    restore_error: str | None = None

    def _restore() -> None:
        nonlocal restored, restore_error
        if restored or not original_node:
            return
        try:
            _controller_request(
                base_url,
                "PUT",
                f"/proxies/{encoded_group}",
                secret,
                payload={"name": original_node},
                timeout=5.0,
            )
            restored = True
        except Exception as exc:  # noqa: BLE001
            restore_error = str(exc)

    def _handle_signal(signum: int, _frame: Any) -> None:
        _restore()
        raise SystemExit(128 + signum)

    install_signals = threading.current_thread() is threading.main_thread()
    prev_int = signal.signal(signal.SIGINT, _handle_signal) if install_signals else None
    prev_term = signal.signal(signal.SIGTERM, _handle_signal) if install_signals else None

    records = []
    try:
        for node in target_nodes:
            try:
                _controller_request(
                    base_url,
                    "PUT",
                    f"/proxies/{encoded_group}",
                    secret,
                    payload={"name": node},
                    timeout=5.0,
                )
            except Exception as exc:  # noqa: BLE001
                records.append(
                    {
                        "node": node,
                        "ok": False,
                        "status": None,
                        "elapsed_ms": None,
                        "exit_ip": None,
                        "error": f"switch_failed: {exc}",
                    }
                )
                continue

            if args.settle_ms > 0:
                time.sleep(args.settle_ms / 1000.0)

            res = _http_get_full(args.url, proxy_url, args.timeout, args.user_agent)
            exit_ip = _extract_ip(res.get("raw_preview", ""), res.get("data"))
            records.append(
                {
                    "node": node,
                    "ok": res["ok"] and bool(exit_ip),
                    "status": res["status"],
                    "elapsed_ms": res["elapsed_ms"],
                    "exit_ip": exit_ip,
                    "error": res["error"],
                }
            )
    finally:
        _restore()
        if install_signals:
            signal.signal(signal.SIGINT, prev_int)
            signal.signal(signal.SIGTERM, prev_term)

    return {
        "mode": "isolated_group_egress",
        "group": args.group,
        "proxy": proxy_url,
        "url": args.url,
        "original_node": original_node,
        "restored": restored,
        "restore_error": restore_error,
        "tested_count": len(records),
        "resolved_count": sum(1 for r in records if r["exit_ip"]),
        "results": records,
        "unique_ips": _deduplicate_ips(records),
    }


def _parse_endpoints(raw_endpoints: list[str]) -> list[tuple[str, str]]:
    parsed: list[tuple[str, str]] = []
    for item in raw_endpoints:
        if "=" not in item:
            raise ValueError(f"Endpoint must be 'name=url_template', got: {item}")
        name, template = item.split("=", 1)
        name = name.strip()
        template = template.strip()
        if not name or "{ip}" not in template:
            raise ValueError(f"Endpoint '{item}' must have a name and '{{ip}}' placeholder")
        parsed.append((name, template))
    return parsed


def _load_ips(args: argparse.Namespace) -> list[str]:
    ips: list[str] = []
    if args.ips:
        ips.extend(ip.strip() for ip in args.ips.split(",") if ip.strip())
    if args.from_egress:
        data = json.loads(Path(args.from_egress).read_text(encoding="utf-8"))
        for item in data.get("unique_ips") or []:
            ip = item.get("ip")
            if isinstance(ip, str) and ip.strip():
                ips.append(ip.strip())
    seen: set[str] = set()
    unique: list[str] = []
    for ip in ips:
        if ip not in seen and _valid_ip(ip):
            seen.add(ip)
            unique.append(ip)
    if args.limit and args.limit > 0:
        unique = unique[: args.limit]
    return unique


def run_query(args: argparse.Namespace) -> dict[str, Any]:
    ips = _load_ips(args)
    if not ips:
        raise ValueError("No valid IPs provided via --ips or --from-egress")
    endpoints = _parse_endpoints(args.endpoint or [])
    if not endpoints:
        raise ValueError("Provide at least one --endpoint name=https://.../{ip}")

    results_by_ip: dict[str, dict[str, Any]] = {ip: {"ip": ip, "sources": {}} for ip in ips}

    def _query_one(ip: str, name: str, template: str) -> tuple[str, str, dict[str, Any]]:
        if args.delay_ms > 0:
            time.sleep(args.delay_ms / 1000.0)
        url = template.format(ip=urllib.parse.quote(ip, safe=""))
        return ip, name, _http_get_full(url, args.proxy, args.timeout, args.user_agent)

    tasks = [(ip, name, tmpl) for ip in ips for name, tmpl in endpoints]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = [pool.submit(_query_one, ip, name, tmpl) for ip, name, tmpl in tasks]
        for fut in concurrent.futures.as_completed(futures):
            ip, name, res = fut.result()
            results_by_ip[ip]["sources"][name] = res

    coverage: dict[str, dict[str, int]] = {}
    for name, _ in endpoints:
        ok_count = sum(1 for ip in ips if results_by_ip[ip]["sources"][name]["ok"])
        json_ok_count = sum(
            1
            for ip in ips
            if results_by_ip[ip]["sources"][name]["ok"]
            and results_by_ip[ip]["sources"][name]["json_valid"]
        )
        coverage[name] = {
            "total": len(ips),
            "http_2xx": ok_count,
            "json_ok": json_ok_count,
        }

    return {
        "mode": "direct_ip_query",
        "proxy": args.proxy,
        "endpoints": [{"name": name, "template": tmpl} for name, tmpl in endpoints],
        "ip_count": len(ips),
        "coverage": coverage,
        "results": [results_by_ip[ip] for ip in ips],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safe, API-agnostic egress identification and decoupled IP intelligence query helper."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_egress = sub.add_parser("egress", help="Stage 1: Identify exit IPs over an isolated proxy/group.")
    p_egress.add_argument("--current-only", action="store_true", help="Check current exit of --proxy without switching any group")
    p_egress.add_argument("--group", help="Isolated Selector group authorized for temporary switching")
    p_egress.add_argument("--allow-main-group", action="store_true", help="Override main-group guardrail (explicit user consent only)")
    p_egress.add_argument("--proxy", action="append", help="Local proxy URL (e.g. http://127.0.0.1:7891); repeatable with --current-only")
    p_egress.add_argument("--controller", help="External Controller URL")
    p_egress.add_argument("--secret-env", default="MIHOMO_SECRET", help="Environment variable holding controller secret")
    p_egress.add_argument("--config", help="Optional local config.yaml path for controller discovery")
    p_egress.add_argument("--nodes", help="Comma-separated subset of node names to test")
    p_egress.add_argument("--match", help="Regex filter for node names")
    p_egress.add_argument("--limit", type=int, default=0, help="Max nodes to test (0 = all matching)")
    p_egress.add_argument("--url", default=DEFAULT_EGRESS_URL, help=f"IP-echo URL (default: {DEFAULT_EGRESS_URL})")
    p_egress.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout seconds (default: 8.0)")
    p_egress.add_argument("--settle-ms", type=int, default=150, help="Pause after switching a node in ms (default: 150)")
    p_egress.add_argument("--user-agent", default=DEFAULT_UA, help="HTTP User-Agent header")
    p_egress.add_argument("--out", help="Write full JSON result to file")

    p_query = sub.add_parser("query", help="Stage 2: Query arbitrary IP intelligence endpoints directly by IP.")
    p_query.add_argument("--ips", help="Comma-separated public IPs")
    p_query.add_argument("--from-egress", help="Read deduplicated unique_ips from a Stage-1 egress JSON file")
    p_query.add_argument("--endpoint", action="append", help="Endpoint template as name=https://.../{ip} (repeatable)")
    p_query.add_argument("--proxy", help="Optional stable proxy URL for direct IP lookups (never switches groups)")
    p_query.add_argument("--limit", type=int, default=0, help="Max unique IPs to query (useful for preflight)")
    p_query.add_argument("--concurrency", type=int, default=4, help="Max concurrent requests (default: 4)")
    p_query.add_argument("--delay-ms", type=int, default=0, help="Optional per-request pacing delay in ms")
    p_query.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout seconds (default: 8.0)")
    p_query.add_argument("--user-agent", default=DEFAULT_UA, help="HTTP User-Agent header")
    p_query.add_argument("--out", help="Write full JSON result to file")

    args = parser.parse_args(argv)
    try:
        output = run_egress(args) if args.command == "egress" else run_query(args)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    rendered = json.dumps(output, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
