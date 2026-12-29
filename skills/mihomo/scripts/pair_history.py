#!/usr/bin/env python3
"""Open the Dashboard after an authorized local Recorder deployment."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit

from register_history import RegistrationError, local_controller, service_identity
from _common import controller_request


def dashboard_endpoint(value: str) -> tuple[str, str]:
    """Canonical browser origin and full Dashboard URL, with no credentials."""
    try:
        if not value or any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in value):
            raise ValueError
        u = urlsplit(value)
        host = u.hostname
        if u.scheme not in ("http", "https") or not host or u.username is not None or u.password is not None or u.query or u.fragment:
            raise ValueError
        if u.scheme == "http" and host != "localhost" and not ipaddress.ip_address(host).is_loopback:
            raise ValueError
        port = u.port
        if port == 0:
            raise ValueError
        host = f"[{host}]" if ":" in host else host.encode("idna").decode("ascii")
        if port is not None and port != (443 if u.scheme == "https" else 80):
            host += f":{port}"
        origin = f"{u.scheme}://{host}"
        return origin, urlunsplit((u.scheme, host, u.path or "/", "", ""))
    except (ValueError, UnicodeError):
        raise RegistrationError("Use an exact HTTPS or loopback HTTP Dashboard URL without credentials, query or fragment.") from None


def browser_opener():
    """Return a callable only for a verified original user's graphical session."""
    if os.name == "nt":
        import ctypes
        if ctypes.windll.shell32.IsUserAnAdmin() or not ctypes.windll.user32.GetShellWindow():
            return None
        return os.startfile

    def launch(command):
        def open_url(url):
            result = subprocess.run(
                [*command, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=15, check=False,
            )
            if result.returncode:
                raise RegistrationError("Unable to open the Dashboard in the original user's session.")
        return open_url

    if os.geteuid() == 0:
        if sys.platform != "darwin":
            return None
        import pwd
        try:
            original = pwd.getpwuid(int(os.environ.get("SUDO_UID", "-1")))
            if (
                original.pw_uid == 0 or original.pw_name != os.environ.get("SUDO_USER")
                or Path("/dev/console").stat().st_uid != original.pw_uid
            ):
                return None
        except (KeyError, ValueError, OSError):
            return None
        return launch([
            "/bin/launchctl", "asuser", str(original.pw_uid),
            "/usr/bin/sudo", "-n", "-u", original.pw_name, "--", "/usr/bin/open",
        ])

    if sys.platform == "darwin":
        if Path("/dev/console").stat().st_uid == os.getuid():
            return launch(["/usr/bin/open"])
    elif (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and Path("/usr/bin/xdg-open").is_file():
        return launch(["/usr/bin/xdg-open"])
    return None


def recorder_endpoint(config: dict) -> str:
    endpoint = urlsplit("http://" + config["listen"])
    if (
        not endpoint.hostname or not ipaddress.ip_address(endpoint.hostname).is_loopback
        or not endpoint.port or endpoint.username is not None or endpoint.password is not None
        or endpoint.path or endpoint.query or endpoint.fragment
    ):
        raise RegistrationError("Expected Recorder's private loopback listener.")
    return "http://" + config["listen"]


def loopback_endpoint(value: str) -> bool:
    return urlsplit(value).hostname in ("127.0.0.1", "::1", "localhost")


def verified_link(raw: str, dashboard: str, backend_id: str, config: dict, managed_controller: str | None = None) -> tuple[str, str | None]:
    """Reject unexpected child output before handing it to a browser."""
    link = raw.strip()
    try:
        prefix = dashboard + "#recorderPair="
        if not link.startswith(prefix):
            raise ValueError
        fragment = link[len(prefix):]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,12000}", fragment):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(fragment + "=" * (-len(fragment) % 4)))
        expected = config.get("publicBase") or recorder_endpoint(config)
        if (
            data.get("v") != 1 or data.get("backendId") != backend_id or data.get("baseUrl") != expected
            or data.get("managedController") != managed_controller
            or (managed_controller is not None and not re.fullmatch(r"[A-Za-z0-9_-]{43}", data.get("requestId", "")))
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", data.get("code", ""))
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError):
        raise RegistrationError("Recorder did not return the expected one-time Dashboard link.") from None
    return link, data.get("requestId") if managed_controller else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mihomo-config", required=True, type=Path)
    parser.add_argument("--recorder-bin", required=True, type=Path)
    parser.add_argument("--recorder-config", required=True, type=Path)
    parser.add_argument("--service-user", help="existing non-root Recorder owner (authorized root on POSIX)")
    parser.add_argument("--id", required=True, help="existing Recorder backend ID")
    parser.add_argument("--dashboard-url", required=True, help="explicit, authorized browser Dashboard URL")
    parser.add_argument("--controller-alias", help="exact, already registered Dashboard Controller alias")
    parser.add_argument("--reconnect", action="store_true", help="explicitly pair a new browser profile")
    parser.add_argument("--link-only", action="store_true", help="return the link to an authorized private caller, never a log")
    args = parser.parse_args()
    try:
        origin, dashboard = dashboard_endpoint(args.dashboard_url)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", args.id):
            raise RegistrationError("Expected the existing stable Recorder backend ID.")
        native = args.mihomo_config.resolve(strict=True)
        recorder = args.recorder_bin.resolve(strict=True)
        config_path = args.recorder_config.resolve(strict=True)
        if not recorder.is_file() or not config_path.is_file() or native.samefile(config_path) or recorder.samefile(config_path):
            raise RegistrationError("Recorder and separate existing configurations are required.")
        identity = service_identity(args.service_user, config_path)
        controller, secret = local_controller(native)
        code, version, _ = controller_request(controller, "GET", "/version", secret, timeout=5)
        if code != 200 or not isinstance(version, dict) or not isinstance(version.get("version"), str):
            raise RegistrationError("The configured local Controller did not verify.")
        config = json.loads(config_path.read_text(encoding="utf-8"))
        backends = [b for b in config["backends"] if b["id"] == args.id]
        if len(backends) != 1 or backends[0].get("url") != controller:
            raise RegistrationError("Recorder backend does not match the verified local Controller.")
        backend = backends[0]
        token = backend.get("readToken")
        if not isinstance(token, str) or not token:
            raise RegistrationError("Recorder backend is missing its existing read authorization.")
        code, capability, _ = controller_request(
            recorder_endpoint(config), "GET", f"/v1/backends/{args.id}/capabilities", token, timeout=5,
        )
        if code != 200 or not isinstance(capability, dict) or capability.get("backendId") != args.id or capability.get("controllerUrl") != controller:
            raise RegistrationError("Running Recorder does not match the verified Controller.")
        if args.controller_alias and (
            args.controller_alias not in (backend.get("controllerAliases") or [])
            or args.controller_alias not in (capability.get("controllerAliases") or [])
        ):
            raise RegistrationError("Dashboard Controller alias must already be independently verified and registered.")

        keys = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}
        child_env = {k: v for k, v in os.environ.items() if k.upper() in keys}
        def invoke(command):
            return subprocess.run(
                [str(recorder), *command, "--config", str(config_path), "--id", args.id],
                env=child_env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, timeout=45 if command[0] == "pair-status" else 15, check=False, **identity,
            )
        def child(command):
            result = invoke(command)
            if result.returncode:
                raise RegistrationError("Recorder is not ready; check its existing service before pairing.")
            return result.stdout

        coverage = json.loads(child(["query", "--kind", "health", "--limit", "1"]))
        if not isinstance(coverage.get("events"), list) or not isinstance(coverage.get("coverage"), dict):
            raise RegistrationError("Recorder did not return a valid history query.")
        if coverage["coverage"].get("storageError"):
            raise RegistrationError("Recorder reported a storage error; leave the proxy running and check Recorder.")
        if not coverage["coverage"].get("lastPollAt"):
            print("Recorder is ready; waiting for its first sample.", file=sys.stderr)

        opener = None if args.link_only else browser_opener()
        already_allowed = origin in (backend.get("origins") or [])
        # Managed local installation proves this browser profile even when the
        # Recorder origin was already allowed. A healthy binding is not replaced.
        selected_controller = args.controller_alias or controller
        endpoints = [origin, recorder_endpoint(config), config.get("publicBase") or recorder_endpoint(config), controller, selected_controller]
        managed = False
        if all(loopback_endpoint(endpoint) for endpoint in endpoints):
            help_result = subprocess.run(
                [str(recorder), "pair", "--help"], env=child_env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15,
                check=False, **identity,
            )
            managed = bool(re.search(r"(?m)^\s+-managed-link(?:\s|$)", help_result.stderr + help_result.stdout))
        # An older or remote Recorder has no machine-verifiable auto-pairing
        # path. Do not open a manual-confirmation screen or issue an unused
        # grant as the normal managed deployment result.
        if not managed and not args.link_only:
            print(json.dumps({"backendId": args.id, "state": "unverified", "reason": "managed_pairing_unavailable"}))
            return 2
        if opener is None and not args.link_only:
            print(json.dumps({"backendId": args.id, "state": "unverified", "reason": "no_verified_browser_session"}))
            return 2
        request_id = None
        if already_allowed and not args.reconnect and not managed:
            link = dashboard
        else:
            grant = config_path.parent / (".pair-" + args.id)
            if grant.exists():
                existing_grant = json.loads(grant.read_text(encoding="utf-8"))
                raw_expiry = existing_grant["Expires"]
                # Go's RFC3339Nano can carry nine fractional digits; Python 3.10
                # accepts at most microsecond precision.
                expiry = re.sub(r"(\.\d{6})\d+(?=Z|[+-]\d{2}:\d{2}$)", r"\1", raw_expiry)
                expires = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
                if expires > datetime.now(timezone.utc) and existing_grant.get("State") != "bound":
                    raise RegistrationError("A one-time authorization is already pending; check its private status or wait for expiry.")
            command = ["pair", "--origin", origin, "--dashboard", dashboard,
                       "--managed-link" if managed else "--link"]
            if managed and args.controller_alias:
                command += ["--controller-alias", args.controller_alias]
            link, request_id = verified_link(
                child(command), dashboard, args.id, config,
                selected_controller if managed else None,
            )
        if opener is not None:
            try:
                opener(link)
                if not request_id:
                    raise RegistrationError("Managed authorization did not contain a request ID.")
                result = invoke(["pair-status", "--request-id", request_id, "--wait", "30"])
                status = json.loads(result.stdout)
                if status.get("requestId") != request_id or status.get("backendId") != args.id or status.get("state") not in ("issued", "exchanged", "bound", "expired", "unknown", "unavailable"):
                    raise RegistrationError("Recorder did not return valid managed pairing status.")
                print(json.dumps(status))
                return 0 if result.returncode == 0 and status["state"] == "bound" else 2
            except (OSError, RegistrationError, subprocess.SubprocessError):
                print(json.dumps({"backendId": args.id, "requestId": request_id, "state": "unverified", "reason": "browser_or_status_unavailable"}))
                return 2
        print(link)
        return 0
    except RegistrationError as exc:
        print(exc, file=sys.stderr)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, subprocess.SubprocessError):
        print("Unable to verify or pair the existing Recorder. The proxy and Recorder lifecycle were not changed.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
