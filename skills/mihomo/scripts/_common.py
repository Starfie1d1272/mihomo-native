"""Shared stdlib-only helpers for Mihomo Skill scripts."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

LOOPBACK = "127.0.0.1"


def default_config_candidates() -> tuple[Path, ...]:
    program_data = Path(os.environ.get("ProgramData", "C:/ProgramData"))
    return (
        Path("/Library/Application Support/mihomo/config.yaml"),
        Path("/etc/mihomo/config.yaml"),
        program_data / "mihomo" / "config.yaml",
        Path.home() / ".config" / "mihomo" / "config.yaml",
        Path("/usr/local/etc/mihomo/config.yaml"),
        Path("/opt/homebrew/etc/mihomo/config.yaml"),
    )


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def controller_opener() -> urllib.request.OpenerDirector:
    """Bypass system proxy env vars and never follow redirects with Bearer auth."""
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _NoRedirectHandler(),
    )


def normalize_controller(raw: str | None) -> str:
    value = (raw or "").strip().strip("'\"")
    if not value:
        return f"http://{LOOPBACK}:9090"
    if value.startswith(("http://", "https://")):
        return value.rstrip("/")
    if value.startswith(":"):
        return f"http://{LOOPBACK}{value}"
    return f"http://{value.rstrip('/')}"


def discover_config_path(explicit: str | None = None) -> Path | None:
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.is_file() else None
    env_cfg = os.environ.get("MIHOMO_CONFIG")
    if env_cfg:
        p = Path(env_cfg).expanduser()
        if p.is_file():
            return p
    for candidate in default_config_candidates():
        if candidate.is_file():
            return candidate
    return None


def parse_local_config_hints(config_path: Path | None) -> dict[str, Any]:
    """Extract controller, secret, and listeners from Mihomo YAML (stdlib only).

    Supports both indented (`  - name:`) and PyYAML default zero-indent (`- name:`)
    sequence styles under `listeners:`.
    """
    hints: dict[str, Any] = {"controller": None, "secret": None, "listeners": []}
    if not config_path:
        return hints
    try:
        lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return hints

    in_listeners = False
    current: dict[str, Any] | None = None
    wanted_keys = {"name", "type", "port", "listen", "proxy"}

    def _flush() -> None:
        nonlocal current
        if current:
            hints["listeners"].append(current)
            current = None

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        # Handle sequence item at column 0 or indented while inside listeners:
        if in_listeners:
            m_item = re.match(r"^\s*-\s*([A-Za-z0-9_-]+)\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_item:
                _flush()
                k, v = m_item.group(1), m_item.group(2).strip().strip("'\"")
                current = {k: int(v) if k == "port" and v.isdigit() else v} if k in wanted_keys else {}
                continue
            if line.startswith((" ", "\t")):
                m_kv = re.match(r"^\s+([A-Za-z0-9_-]+)\s*:\s*(.+?)(?:\s+#.*)?$", line)
                if m_kv and current is not None:
                    k = m_kv.group(1)
                    if k in wanted_keys:
                        v = m_kv.group(2).strip().strip("'\"")
                        current[k] = int(v) if k == "port" and v.isdigit() else v
                continue
            # Non-indented, non-sequence line -> left listeners block
            _flush()
            in_listeners = False

        if not line.startswith((" ", "\t")):
            if re.match(r"^listeners\s*:", line):
                in_listeners = True
                continue
            m_ctrl = re.match(r"^external-controller\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_ctrl:
                hints["controller"] = normalize_controller(m_ctrl.group(1))
                continue
            m_sec = re.match(r"^secret\s*:\s*(.+?)(?:\s+#.*)?$", line)
            if m_sec:
                val = m_sec.group(1).strip().strip("'\"")
                if val:
                    hints["secret"] = val

    _flush()
    return hints


def resolve_controller(
    controller: str | None = None,
    secret_env: str | None = "MIHOMO_SECRET",
    config_path: str | None = None,
) -> tuple[str, str | None, Path | None, list[dict[str, Any]]]:
    cfg = discover_config_path(config_path)
    hints = parse_local_config_hints(cfg)
    base_url = normalize_controller(
        controller or os.environ.get("MIHOMO_CONTROLLER") or hints["controller"]
    )
    env_secret = os.environ.get(secret_env) if secret_env else None
    secret = env_secret or hints["secret"]
    return base_url, secret, cfg, hints["listeners"]


def controller_request(
    base_url: str,
    method: str,
    path: str,
    secret: str | None,
    payload: dict[str, Any] | None = None,
    timeout: float = 5.0,
) -> tuple[int | None, Any, str | None]:
    headers = {"Accept": "application/json"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with controller_opener().open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw) if raw else None, None
    except urllib.error.HTTPError as exc:
        return exc.code, None, f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return None, None, str(exc)


def write_json_output(data: dict[str, Any], out_path: str | None) -> None:
    rendered = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if not out_path:
        print(rendered, end="")
        return
    target = Path(out_path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(rendered)
    else:
        target.write_text(rendered, encoding="utf-8")
