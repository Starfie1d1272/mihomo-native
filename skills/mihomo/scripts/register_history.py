#!/usr/bin/env python3
"""Register the active local Native Controller with an installed Recorder."""

from __future__ import annotations

import argparse
import ipaddress
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

import yaml

from _common import controller_request, normalize_controller


class RegistrationError(Exception):
    """Safe message for a failed Native registration."""


def local_controller(config: Path) -> tuple[str, str]:
    """Extract the exact Controller/secret pair from the caller-selected config."""
    try:
        obj = yaml.safe_load(config.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            raise ValueError
        bind = obj.get("external-controller")
        secret = obj.get("secret", "")
        if secret is None:
            secret = ""
        if not isinstance(bind, str) or not bind.strip() or not isinstance(secret, str):
            raise ValueError
        endpoint = urlsplit(normalize_controller(bind))
        host, port = endpoint.hostname, endpoint.port
        if (
            endpoint.scheme != "http"
            or not host
            or not port
            or endpoint.username is not None
            or endpoint.password is not None
            or endpoint.path
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError
        if host == "localhost":
            host = "127.0.0.1"
        address = ipaddress.ip_address(host)
        if address.is_unspecified:
            address = ipaddress.ip_address("127.0.0.1" if address.version == 4 else "::1")
        if not address.is_loopback:
            raise ValueError
        if any(c in secret for c in map(chr, (0, 10, 13))):
            raise ValueError
    except (OSError, UnicodeError, yaml.YAMLError, ValueError):
        raise RegistrationError("Expected an active Native config with a local HTTP Controller.") from None
    if address.version == 6:
        return f"http://[{address}]:{port}", secret
    return f"http://{address}:{port}", secret


def service_identity(username: str | None, recorder_config: Path) -> dict:
    if username is None:
        if os.name == "posix" and os.geteuid() == 0 and recorder_config.stat().st_uid != 0:
            raise RegistrationError("Recorder config belongs to a non-root account; specify its existing owner with --service-user.")
        return {}
    if os.name != "posix" or os.geteuid() != 0:
        raise RegistrationError("--service-user requires an authorized root invocation on POSIX.")
    import pwd

    try:
        user = pwd.getpwnam(username)
    except KeyError:
        raise RegistrationError("Recorder service account does not exist.") from None
    if user.pw_uid == 0 or recorder_config.stat().st_uid != user.pw_uid:
        raise RegistrationError("Recorder config must already belong to its non-root service account.")
    return {"user": user.pw_uid, "group": user.pw_gid, "extra_groups": [], "umask": 0o077}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mihomo-config", required=True, type=Path, help="active, authorized local Native config")
    parser.add_argument("--recorder-bin", required=True, type=Path, help="verified Recorder binary")
    parser.add_argument("--recorder-config", required=True, type=Path, help="existing Recorder configuration")
    parser.add_argument("--service-user", help="dedicated Recorder account (authorized root on POSIX only)")
    parser.add_argument("--id", required=True, help="stable Recorder backend ID")
    parser.add_argument("--connections", action="store_true", help="enable only for an authorized connection scope")
    args = parser.parse_args()

    try:
        recorder = args.recorder_bin.resolve(strict=True)
        recorder_config = args.recorder_config.resolve(strict=True)
        if not recorder.is_file() or not recorder_config.is_file():
            raise RegistrationError("Recorder and its existing configuration are required.")
        native_config = args.mihomo_config.resolve(strict=True)
        if recorder.samefile(recorder_config) or native_config.samefile(recorder_config):
            raise RegistrationError("The Recorder and Mihomo configuration files must be separate.")
        identity = service_identity(args.service_user, recorder_config)
        url, secret = local_controller(native_config)
        code, version, _ = controller_request(url, "GET", "/version", secret, timeout=5)
        if code != 200 or not isinstance(version, dict) or not isinstance(version.get("version"), str):
            raise RegistrationError("The configured local Controller did not verify; no Recorder setting was changed.")
        command = [
            str(recorder), "add", "--config", str(recorder_config),
            "--id", args.id, "--url", url,
        ]
        # Keep deployment credentials out of arguments, stdout, and the parent's environment.
        keys = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}
        child_env = {k: v for k, v in os.environ.items() if k.upper() in keys}
        if secret:
            child_env["MIHOMO_CONTROLLER_SECRET"] = secret
            command += ["--secret-env", "MIHOMO_CONTROLLER_SECRET"]
        if args.connections:
            command.append("--connections")
        result = subprocess.run(
            command, env=child_env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=15, check=False, **identity,
        )
        if result.returncode:
            raise RegistrationError("Recorder did not accept the binding. Check the ID, existing binding, and authorization.")
    except RegistrationError as exc:
        print(exc, file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, RuntimeError):
        print("Unable to open the configured files or run Recorder.", file=sys.stderr)
        return 1

    print("Local Controller registered. Start or restart only the Recorder service if needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
