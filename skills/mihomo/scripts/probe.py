"""Safe, API-agnostic egress & IP-lookup helper for Mihomo (Python 3.10+ stdlib only)."""

from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import json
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402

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
GROUP_TYPES = {"Selector", "URLTest", "Fallback", "LoadBalance", "Smart", "Relay"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

DEFAULT_EGRESS_URL = "https://api.ipquery.io/?format=json"
DEFAULT_UA = "mihomo-skill-probe/1.0"


def _normalize_public_ip(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        ip_obj = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    return str(ip_obj) if ip_obj.is_global else None


def _extract_public_ip(text: str, parsed_json: Any) -> str | None:
    if isinstance(parsed_json, dict):
        for container in (parsed_json, parsed_json.get("data")):
            if not isinstance(container, dict):
                continue
            for key in ("ip", "query", "ip_address"):
                norm = _normalize_public_ip(container.get(key))
                if norm:
                    return norm
    return _normalize_public_ip(text)


def _redact_url_template(template: str) -> str:
    parsed = urllib.parse.urlsplit(template)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return urllib.parse.urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _format_http_result(status: int, raw: str, elapsed_ms: float, err: str | None) -> dict[str, Any]:
    parsed = None
    json_valid = False
    try:
        parsed = json.loads(raw)
        json_valid = True
    except json.JSONDecodeError:
        parsed = None
    out: dict[str, Any] = {
        "ok": 200 <= status < 300,
        "status": status,
        "elapsed_ms": elapsed_ms,
        "json_valid": json_valid,
        "data": parsed,
        "error": err,
    }
    if not json_valid and raw:
        out["raw_preview"] = raw[:300]
    return out


def _http_get_full(
    url: str,
    proxy_url: str | None,
    timeout: float,
    user_agent: str,
) -> dict[str, Any]:
    """Fetch full response body without truncating valid JSON.

    When `proxy_url` is set, forces the request through that proxy via
    `req.set_proxy()` on a `ProxyHandler({})` opener so `NO_PROXY` and OS proxy
    bypass lists cannot silently bypass the intended test exit.
    """
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json, text/plain;q=0.9, */*;q=0.8", "User-Agent": user_agent},
        method="GET",
    )
    if proxy_url:
        parsed_proxy = urllib.parse.urlsplit(proxy_url)
        if not parsed_proxy.scheme or not parsed_proxy.netloc:
            raise ValueError(f"Invalid proxy URL: {proxy_url}")
        req.set_proxy(parsed_proxy.netloc, parsed_proxy.scheme)
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _common._NoRedirectHandler(),
        )
    else:
        opener = urllib.request.build_opener()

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


def _deduplicate_public_ips(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_ip: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        if not rec.get("ok"):
            continue
        ip = _normalize_public_ip(rec.get("exit_ip"))
        if ip:
            by_ip[ip].append(rec.get("node") or rec.get("proxy") or "unknown")
    return [
        {"ip": ip, "count": len(labels), "nodes": labels}
        for ip, labels in sorted(by_ip.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]


def _verify_isolated_listener(
    proxy_url: str,
    group: str,
    listeners: list[dict[str, Any]] | None,
    config_status: str = "ok",
    config_error: str | None = None,
) -> None:
    parsed = urllib.parse.urlsplit(proxy_url)
    if parsed.scheme != "http":
        raise ValueError(f"Batch egress probing requires a local HTTP proxy URL, got: {_redact_url_template(proxy_url)}")
    if (parsed.hostname or "").lower() not in LOOPBACK_HOSTS:
        raise ValueError(
            f"Batch egress probing requires a loopback proxy host ({', '.join(sorted(LOOPBACK_HOSTS))}), "
            f"got: {parsed.hostname!r}"
        )
    port = parsed.port
    if not port:
        raise ValueError(f"Proxy URL must specify an explicit port: {_redact_url_template(proxy_url)}")
    if listeners is None:
        if config_status == "permission_denied":
            raise ValueError(
                f"Cannot verify isolated listener binding: {config_error}. "
                "Grant read-only ACL access to the device owner (see deploy/<os>/README.md) "
                "or pass a readable --config copy."
            )
        raise ValueError(
            "Cannot confirm isolated binding: no readable Mihomo config was found. "
            "Pass --config pointing to the active Mihomo config with a dedicated listener, "
            "or use --current-only."
        )
    matched = [
        item for item in listeners
        if item.get("port") == port and item.get("proxy") == group
    ]
    if not matched:
        raise ValueError(
            f"Cannot confirm isolated binding: no active listener binds port {port} to group '{group}'. "
            "Pass --config pointing to the active Mihomo config with a dedicated fixed-egress listener, "
            "or use --current-only."
        )


def _load_prior_egress_checkpoint(
    out_path: str,
    group: str,
    proxy_url: str,
    url: str,
) -> tuple[dict[str, dict[str, Any]], str | None]:
    path = Path(out_path).expanduser()
    if not path.is_file():
        return {}, None
    try:
        prior = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to load prior egress file '{out_path}': {exc}") from exc
    if not isinstance(prior, dict) or prior.get("mode") != "isolated_group_egress":
        raise ValueError(f"Prior file '{out_path}' is not an isolated_group_egress output")
    expected_proxy = _redact_url_template(proxy_url)
    expected_url = _redact_url_template(url)
    if prior.get("group") and prior.get("group") != group:
        raise ValueError(
            f"Prior egress file '{out_path}' belongs to group '{prior.get('group')}', not '{group}'"
        )
    if prior.get("proxy") and prior.get("proxy") != expected_proxy:
        raise ValueError(
            f"Prior egress file '{out_path}' belongs to proxy '{prior.get('proxy')}', not '{expected_proxy}'"
        )
    if prior.get("url") and prior.get("url") != expected_url:
        raise ValueError(
            f"Prior egress file '{out_path}' belongs to URL '{prior.get('url')}', not '{expected_url}'"
        )
    records_by_node: dict[str, dict[str, Any]] = {}
    for rec in prior.get("results") or []:
        if isinstance(rec, dict) and isinstance(rec.get("node"), str):
            records_by_node[rec["node"]] = rec
    prior_orig = prior.get("original_node")
    return records_by_node, (prior_orig if isinstance(prior_orig, str) and prior_orig else None)


def exec_egress(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if args.current_only:
        proxies = args.proxy or []
        if not proxies:
            raise ValueError("--current-only requires at least one --proxy URL")
        records: list[dict[str, Any]] = []
        for proxy_url in proxies:
            res = _http_get_full(args.url, proxy_url, args.timeout, args.user_agent)
            exit_ip = _extract_public_ip(res.get("raw_preview", ""), res.get("data")) if res["ok"] else None
            records.append(
                {
                    "proxy": _redact_url_template(proxy_url),
                    "ok": bool(res["ok"] and exit_ip),
                    "status": res["status"],
                    "elapsed_ms": res["elapsed_ms"],
                    "exit_ip": exit_ip,
                    "error": res["error"] or (None if exit_ip else "no_public_ip"),
                }
            )
        return {
            "mode": "current_only",
            "url": _redact_url_template(args.url),
            "results": records,
            "unique_ips": _deduplicate_public_ips(records),
        }, 0

    if not args.group:
        raise ValueError("--group is required unless --current-only is set")
    if not args.proxy or len(args.proxy) != 1:
        raise ValueError("Specify exactly one isolated --proxy URL bound to --group")
    if args.group.strip().lower() in PROTECTED_MAIN_GROUPS or args.group.strip() in PROTECTED_MAIN_GROUPS:
        raise ValueError(
            f"Refusing to mutate protected main group '{args.group}'. "
            "Use a dedicated isolated Selector group bound to its own listener, or --current-only."
        )

    resume = bool(getattr(args, "resume", False))
    retry_failed = bool(getattr(args, "retry_failed", False))
    out_path = getattr(args, "out", None)
    if (resume or retry_failed) and not out_path:
        raise ValueError("--resume and --retry-failed require --out <file.json>")

    ctx = _common.resolve_controller(
        controller=args.controller, secret_env=args.secret_env, config_path=args.config
    )
    _verify_isolated_listener(args.proxy[0], args.group, ctx.listeners, ctx.config_status, ctx.config_error)

    status, proxies_data, err = _common.controller_request(ctx.base_url, "GET", "/proxies", ctx.secret, timeout=5.0)
    if status != 200 or not isinstance(proxies_data, dict):
        raise ValueError(f"Failed to read /proxies from {ctx.base_url}: {err or f'HTTP {status}'}")

    all_proxies = proxies_data.get("proxies") or {}
    group_info = all_proxies.get(args.group)
    if not isinstance(group_info, dict):
        raise ValueError(f"Group '{args.group}' not found on controller {ctx.base_url}")
    if group_info.get("type") != "Selector":
        raise ValueError(
            f"Group '{args.group}' has type '{group_info.get('type')}', not 'Selector'; "
            "refusing batch switching."
        )

    original_node = group_info.get("now")
    all_nodes: list[str] = list(group_info.get("all") or [])
    if not original_node or original_node not in all_nodes:
        raise ValueError(
            f"Group '{args.group}' has no restorable current selection ('now': {original_node!r}); "
            "refusing batch switching."
        )
    leaf_nodes = [
        n for n in all_nodes
        if n not in {"DIRECT", "REJECT"}
        and (all_proxies.get(n) or {}).get("type") not in GROUP_TYPES
    ]
    if args.nodes:
        requested = [n.strip() for n in args.nodes.split(",") if n.strip()]
        target_nodes = [n for n in requested if n in leaf_nodes]
    else:
        target_nodes = leaf_nodes

    if args.match:
        pattern = re.compile(args.match)
        target_nodes = [n for n in target_nodes if pattern.search(n)]
    if args.limit and args.limit > 0:
        target_nodes = target_nodes[: args.limit]

    proxy_url = args.proxy[0]
    current_now = original_node
    records_by_node: dict[str, dict[str, Any]] = {}
    if (resume or retry_failed) and out_path:
        records_by_node, prior_orig = _load_prior_egress_checkpoint(
            out_path, args.group, proxy_url, args.url
        )
        if prior_orig:
            if prior_orig not in all_nodes:
                raise ValueError(
                    f"Checkpoint original_node '{prior_orig}' is no longer in group '{args.group}'; "
                    "refusing to resume with stale state."
                )
            # Preserve pre-probe original_node if a previous run was killed mid-switch.
            original_node = prior_orig

    pending_nodes: list[str] = []
    for node in target_nodes:
        prior_rec = records_by_node.get(node)
        if prior_rec is None:
            pending_nodes.append(node)
        elif retry_failed and not prior_rec.get("ok"):
            pending_nodes.append(node)

    encoded_group = urllib.parse.quote(args.group, safe="")
    restored = len(pending_nodes) == 0 and current_now == original_node
    restore_error: str | None = None

    def _build_payload(completed: bool) -> dict[str, Any]:
        merged = list(records_by_node.values())
        return {
            "mode": "isolated_group_egress",
            "group": args.group,
            "proxy": _redact_url_template(proxy_url),
            "url": _redact_url_template(args.url),
            "original_node": original_node,
            "restored": restored,
            "restore_error": restore_error,
            "completed": completed,
            "tested_count": len(merged),
            "resolved_count": sum(1 for r in merged if r.get("ok")),
            "results": merged,
            "unique_ips": _deduplicate_public_ips(merged),
        }

    def _checkpoint(completed: bool = False) -> None:
        if out_path:
            _common.write_json_output(_build_payload(completed=completed), out_path)

    def _restore_and_verify() -> None:
        nonlocal restored, restore_error
        if restored or not original_node:
            return
        put_status, _, put_err = _common.controller_request(
            ctx.base_url, "PUT", f"/proxies/{encoded_group}", ctx.secret, payload={"name": original_node}, timeout=5.0
        )
        if put_status not in {200, 204}:
            restore_error = f"restore_put_failed: {put_err or f'HTTP {put_status}'}"
            return
        get_status, check_data, get_err = _common.controller_request(
            ctx.base_url, "GET", f"/proxies/{encoded_group}", ctx.secret, timeout=5.0
        )
        if get_status != 200 or not isinstance(check_data, dict):
            restore_error = f"restore_verify_failed: {get_err or f'HTTP {get_status}'}"
            return
        actual_now = check_data.get("now")
        if actual_now != original_node:
            restore_error = f"restore_mismatch: expected '{original_node}', actual '{actual_now}'"
            return
        restored = True

    def _handle_signal(signum: int, _frame: Any) -> None:
        _restore_and_verify()
        _checkpoint(completed=False)
        raise SystemExit(128 + signum)

    install_signals = threading.current_thread() is threading.main_thread()
    prev_int = signal.signal(signal.SIGINT, _handle_signal) if install_signals else None
    prev_term = signal.signal(signal.SIGTERM, _handle_signal) if install_signals else None

    completed_all = False
    if out_path and pending_nodes:
        # Persist initial original_node before the first switch so hard kills can restore accurately.
        _checkpoint(completed=False)
    try:
        for idx, node in enumerate(pending_nodes, start=1):
            sw_status, _, sw_err = _common.controller_request(
                ctx.base_url, "PUT", f"/proxies/{encoded_group}", ctx.secret, payload={"name": node}, timeout=5.0
            )
            if sw_status not in {200, 204}:
                records_by_node[node] = {
                    "node": node,
                    "ok": False,
                    "status": sw_status,
                    "elapsed_ms": None,
                    "exit_ip": None,
                    "error": f"switch_failed: {sw_err or f'HTTP {sw_status}'}",
                }
            else:
                if args.settle_ms > 0:
                    time.sleep(args.settle_ms / 1000.0)

                res = _http_get_full(args.url, proxy_url, args.timeout, args.user_agent)
                exit_ip = _extract_public_ip(res.get("raw_preview", ""), res.get("data")) if res["ok"] else None
                records_by_node[node] = {
                    "node": node,
                    "ok": bool(res["ok"] and exit_ip),
                    "status": res["status"],
                    "elapsed_ms": res["elapsed_ms"],
                    "exit_ip": exit_ip,
                    "error": res["error"] or (None if exit_ip else "no_public_ip"),
                }
            if out_path and idx % 5 == 0:
                _checkpoint(completed=False)
        completed_all = True
    finally:
        _restore_and_verify()
        _checkpoint(completed=completed_all)
        if install_signals:
            signal.signal(signal.SIGINT, prev_int)
            signal.signal(signal.SIGTERM, prev_term)

    exit_code = 0 if restored else 1
    return _build_payload(completed=completed_all), exit_code


def _parse_endpoints(raw_endpoints: list[str]) -> list[tuple[str, str]]:
    parsed: list[tuple[str, str]] = []
    for item in raw_endpoints:
        if "=" not in item:
            raise ValueError(f"Endpoint must be 'name=url_template', got: {item}")
        name, template = (part.strip() for part in item.split("=", 1))
        if not name or "{ip}" not in template:
            raise ValueError(f"Endpoint '{item}' must have a name and '{{ip}}' placeholder")
        parsed.append((name, template))
    return parsed


def _load_public_ips(args: argparse.Namespace) -> list[str]:
    raw_ips: list[str] = []
    if args.ips:
        raw_ips.extend(args.ips.split(","))
    if args.from_egress:
        data = json.loads(Path(args.from_egress).read_text(encoding="utf-8"))
        for item in data.get("unique_ips") or []:
            if isinstance(item, dict) and isinstance(item.get("ip"), str):
                raw_ips.append(item["ip"])
    seen: set[str] = set()
    unique: list[str] = []
    for raw in raw_ips:
        norm = _normalize_public_ip(raw)
        if norm and norm not in seen:
            seen.add(norm)
            unique.append(norm)
    return unique[: args.limit] if (args.limit and args.limit > 0) else unique


def exec_query(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ips = _load_public_ips(args)
    if not ips:
        raise ValueError("No valid public IPs provided via --ips or --from-egress")
    endpoints = _parse_endpoints(args.endpoint or [])
    if not endpoints:
        raise ValueError("Provide at least one --endpoint name=https://.../{ip}")

    results_by_ip: dict[str, dict[str, Any]] = {ip: {"ip": ip, "sources": {}} for ip in ips}

    def _query_one(ip: str, name: str, template: str) -> tuple[str, str, dict[str, Any]]:
        url = template.format(ip=urllib.parse.quote(ip, safe=""))
        return ip, name, _http_get_full(url, args.proxy, args.timeout, args.user_agent)

    tasks = [(ip, name, tmpl) for ip in ips for name, tmpl in endpoints]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = [pool.submit(_query_one, ip, name, tmpl) for ip, name, tmpl in tasks]
        for fut in concurrent.futures.as_completed(futures):
            ip, name, res = fut.result()
            results_by_ip[ip]["sources"][name] = res

    coverage = {
        name: {
            "total": len(ips),
            "http_2xx": sum(1 for ip in ips if results_by_ip[ip]["sources"][name]["ok"]),
            "json_ok": sum(
                1 for ip in ips
                if results_by_ip[ip]["sources"][name]["ok"]
                and results_by_ip[ip]["sources"][name]["json_valid"]
            ),
        }
        for name, _ in endpoints
    }

    return {
        "mode": "direct_ip_query",
        "network_path": f"explicit_proxy({_redact_url_template(args.proxy)})" if args.proxy else "system_default",
        "endpoints": [{"name": name, "template": _redact_url_template(tmpl)} for name, tmpl in endpoints],
        "ip_count": len(ips),
        "coverage": coverage,
        "results": [results_by_ip[ip] for ip in ips],
    }, 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safe, API-agnostic egress identification and decoupled IP intelligence query helper."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_egress = sub.add_parser("egress", help="Stage 1: Identify public exit IPs over an isolated proxy/group.")
    p_egress.add_argument("--current-only", action="store_true", help="Check current exit of --proxy without switching any group")
    p_egress.add_argument("--group", help="Isolated Selector group bound to a dedicated listener")
    p_egress.add_argument("--proxy", action="append", help="Local proxy URL; repeatable with --current-only")
    p_egress.add_argument("--controller", help="External Controller URL")
    p_egress.add_argument("--secret-env", default="MIHOMO_SECRET", help="Env var holding controller secret")
    p_egress.add_argument("--config", help="Active Mihomo config.yaml path for listener binding verification")
    p_egress.add_argument("--nodes", help="Comma-separated subset of node names")
    p_egress.add_argument("--match", help="Regex filter for node names")
    p_egress.add_argument("--limit", type=int, default=0, help="Max nodes to test (0 = all matching)")
    p_egress.add_argument("--url", default=DEFAULT_EGRESS_URL, help=f"IP-echo URL (default: {DEFAULT_EGRESS_URL})")
    p_egress.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout seconds (default: 8.0)")
    p_egress.add_argument("--settle-ms", type=int, default=150, help="Pause after switching a node in ms (default: 150)")
    p_egress.add_argument("--user-agent", default=DEFAULT_UA, help="HTTP User-Agent header")
    p_egress.add_argument("--resume", action="store_true", help="Resume an interrupted run from --out, skipping tested nodes")
    p_egress.add_argument("--retry-failed", action="store_true", help="Resume from --out and re-test failed or untested nodes")
    p_egress.add_argument("--out", help="Write JSON output to file (mode 0600 on POSIX; periodically checkpointed)")

    p_query = sub.add_parser("query", help="Stage 2: Query arbitrary IP intelligence endpoints by public IP.")
    p_query.add_argument("--ips", help="Comma-separated public IPs")
    p_query.add_argument("--from-egress", help="Read deduplicated unique_ips from a Stage-1 egress JSON file")
    p_query.add_argument("--endpoint", action="append", help="Endpoint template as name=https://.../{ip} (repeatable)")
    p_query.add_argument("--proxy", help="Optional explicit proxy URL (default uses system network path)")
    p_query.add_argument("--limit", type=int, default=0, help="Max unique public IPs to query")
    p_query.add_argument("--concurrency", type=int, default=3, help="Max concurrent requests (default: 3)")
    p_query.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout seconds (default: 8.0)")
    p_query.add_argument("--user-agent", default=DEFAULT_UA, help="HTTP User-Agent header")
    p_query.add_argument("--out", help="Write JSON output to file (mode 0600 on POSIX)")

    args = parser.parse_args(argv)
    try:
        output, exit_code = exec_egress(args) if args.command == "egress" else exec_query(args)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    _common.write_json_output(output, args.out)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
