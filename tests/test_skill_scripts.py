from __future__ import annotations

import argparse
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
LOOPBACK = "127.0.0.1"


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load_module("mihomo_common", "skills/mihomo/scripts/_common.py")
snapshot = _load_module("mihomo_snapshot", "skills/mihomo/scripts/snapshot.py")
probe = _load_module("mihomo_probe", "skills/mihomo/scripts/probe.py")


class _MockServer:
    def __init__(self, handler_cls):
        self.server = ThreadingHTTPServer((LOOPBACK, 0), handler_cls)
        self.port = self.server.server_address[1]
        self.url = f"http://{LOOPBACK}:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class SkillScriptsTests(unittest.TestCase):
    def test_native_dashboard_pairing_checks_live_authority_and_opens_once(self):
        from datetime import datetime, timedelta, timezone

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                if self.path == "/version" and self.headers.get("Authorization") == "Bearer controller-secret":
                    data = {"version": "fixture"}
                elif self.path == "/v1/backends/local-1/capabilities" and self.headers.get("Authorization") == "Bearer recorder-read-fixture":
                    data = {"backendId": "local-1", "controllerUrl": self.server.controller_url, "controllerAliases": []}
                else:
                    self.send_error(401)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

        with mock.patch.dict(sys.modules, {"_common": common}):
            registration = _load_module("mihomo_register", "skills/mihomo/scripts/register_history.py")
            with mock.patch.dict(sys.modules, {"register_history": registration}):
                pair = _load_module("mihomo_pair", "skills/mihomo/scripts/pair_history.py")
        with tempfile.TemporaryDirectory() as tmp, _MockServer(Endpoint) as controller, _MockServer(Endpoint) as recorder:
            d = Path(tmp)
            recorder.server.controller_url = controller.url
            native, config, binary = d / "native.yaml", d / "recorder.json", d / "recorder"
            native.write_text(f"external-controller: {controller.url.removeprefix('http://')}\nsecret: controller-secret\n")
            binary.touch()
            backend = {"id": "local-1", "url": controller.url, "readToken": "recorder-read-fixture", "origins": []}
            spec = {"listen": recorder.url.removeprefix("http://"), "backends": [backend]}
            config.write_text(json.dumps(spec))
            dashboard = controller.url + "/ui/"
            grant = {"v": 1, "backendId": "local-1", "baseUrl": recorder.url, "code": "A" * 43, "managedController": controller.url, "requestId": "B" * 43}
            link = dashboard + "#recorderPair=" + base64.urlsafe_b64encode(json.dumps(grant).encode()).decode().rstrip("=")
            args = [
                "pair_history", "--mihomo-config", str(native), "--recorder-bin", str(binary),
                "--recorder-config", str(config), "--id", "local-1", "--dashboard-url", dashboard,
            ]
            opener = mock.Mock()
            commands = []
            support_managed = True
            status_state = "bound"
            ordinary_grant = {k: v for k, v in grant.items() if k not in ("managedController", "requestId")}
            ordinary_link = dashboard + "#recorderPair=" + base64.urlsafe_b64encode(json.dumps(ordinary_grant).encode()).decode().rstrip("=")

            def fake_child(command, **kwargs):
                commands.append(command)
                self.assertNotIn("controller-secret", repr(command))
                self.assertNotIn("recorder-read-fixture", repr(command))
                self.assertNotIn("UNRELATED_SECRET", kwargs["env"])
                if command[1] == "query":
                    return mock.Mock(returncode=0, stdout=json.dumps({"events": [], "coverage": {"storageError": False}}))
                if command[1] == "pair-status":
                    self.assertEqual(command[command.index("--request-id") + 1], grant["requestId"])
                    return mock.Mock(returncode=0 if status_state == "bound" else 1,
                                     stdout=json.dumps({"requestId": grant["requestId"], "backendId": "local-1", "state": status_state}))
                self.assertEqual(command[1], "pair")
                if "--help" in command:
                    return mock.Mock(returncode=1, stdout="", stderr="  -managed-link\n" if support_managed else "  -link\n")
                self.assertIn("--managed-link" if support_managed else "--link", command)
                self.assertEqual(command[command.index("--origin") + 1], controller.url)
                return mock.Mock(returncode=0, stdout=(link if support_managed else ordinary_link) + "\n")

            with (
                mock.patch.object(sys, "argv", args),
                mock.patch.dict(os.environ, {"UNRELATED_SECRET": "not-for-recorder"}),
                mock.patch.object(pair, "browser_opener", return_value=opener),
                mock.patch.object(pair.subprocess, "run", side_effect=fake_child),
                redirect_stdout(io.StringIO()) as stdout,
                redirect_stderr(io.StringIO()) as stderr,
            ):
                before = config.read_bytes()
                self.assertEqual(pair.main(), 0)
                opener.assert_called_once_with(link)
                self.assertEqual([c[1] for c in commands], ["query", "pair", "pair", "pair-status"])
                self.assertIn("first sample", stderr.getvalue())
                self.assertEqual(json.loads(stdout.getvalue())["state"], "bound")
                self.assertNotIn(grant["code"], stderr.getvalue())
                self.assertEqual(config.read_bytes(), before)

                status_state = "exchanged"
                commands.clear()
                opener.reset_mock()
                self.assertEqual(pair.main(), 2)
                self.assertIn('"state": "exchanged"', stdout.getvalue())
                status_state = "bound"

                support_managed = False
                commands.clear()
                opener.reset_mock()
                self.assertEqual(pair.main(), 2)
                opener.assert_not_called()
                self.assertEqual([c[1] for c in commands], ["query", "pair"])
                self.assertNotIn(grant["code"], stderr.getvalue())
                # The explicit private link-only interface still supports ordinary
                # authorization; no manual screen is opened unexpectedly.
                args.append("--link-only")
                commands.clear()
                self.assertEqual(pair.main(), 0)
                self.assertTrue(stdout.getvalue().endswith(ordinary_link + "\n"))
                self.assertEqual([c[1] for c in commands], ["query", "pair", "pair"])
                args.pop()
                support_managed = True

                backend["origins"] = [controller.url]
                config.write_text(json.dumps(spec))
                commands.clear()
                opener.reset_mock()
                self.assertEqual(pair.main(), 0)
                opener.assert_called_once_with(link)
                self.assertEqual([c[1] for c in commands], ["query", "pair", "pair", "pair-status"])

                args.append("--reconnect")
                pending = d / ".pair-local-1"
                future = (datetime.now(timezone.utc) + timedelta(minutes=4)).replace(microsecond=123456)
                pending.write_text(json.dumps({"Expires": future.isoformat().replace(".123456+00:00", ".123456789Z")}))
                commands.clear()
                opener.reset_mock()
                self.assertEqual(pair.main(), 1)
                opener.assert_not_called()
                self.assertEqual([c[1] for c in commands], ["query", "pair"])
                past = (datetime.now(timezone.utc) - timedelta(minutes=4)).replace(microsecond=123456)
                pending.write_text(json.dumps({"Expires": past.isoformat().replace(".123456+00:00", ".123456789Z")}))
                commands.clear()
                self.assertEqual(pair.main(), 0)
                opener.assert_called_once_with(link)
                self.assertEqual([c[1] for c in commands], ["query", "pair", "pair", "pair-status"])
                pending.unlink()

                args.pop()
                backend["origins"] = []
                config.write_text(json.dumps(spec))
                commands.clear()
                with mock.patch.object(pair, "browser_opener", return_value=None):
                    self.assertEqual(pair.main(), 2)
                    self.assertEqual([c[1] for c in commands], ["query", "pair"])
                    self.assertIn('"reason": "no_verified_browser_session"', stdout.getvalue())
                    args.append("--link-only")
                    commands.clear()
                    self.assertEqual(pair.main(), 0)
                    self.assertTrue(stdout.getvalue().endswith(link + "\n"))
                    self.assertEqual([c[1] for c in commands], ["query", "pair", "pair"])
                    args.pop()

                args.extend(["--controller-alias", "https://unverified.example"])
                commands.clear()
                self.assertEqual(pair.main(), 1)
                self.assertEqual(commands, [])
                args[-2:] = []
                recorder.server.controller_url = "http://127.0.0.1:1"
                self.assertEqual(pair.main(), 1)
                self.assertEqual(commands, [])

                args[-1] = "http://192.0.2.1:9090/ui/"
                self.assertEqual(pair.main(), 1)
                self.assertEqual(commands, [])

    def test_native_history_binding_verifies_controller_and_scopes_secret(self):
        secret = "native-test-only # quoted-token"
        requests = []

        class Controller(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                requests.append((self.path, self.headers.get("Authorization")))
                self.send_response(200 if self.headers.get("Authorization") == f"Bearer {secret}" else 401)
                self.end_headers()
                self.wfile.write(b'{"version":"fixture"}')

        with mock.patch.dict(sys.modules, {"_common": common}):
            history = _load_module("mihomo_history_binding", "skills/mihomo/scripts/register_history.py")
        with tempfile.TemporaryDirectory() as tmp, _MockServer(Controller) as controller:
            directory = Path(tmp)
            native = directory / "native.yaml"
            recorder = directory / "recorder"
            recorder.touch()
            recorder_config = directory / "recorder.json"
            recorder_config.write_text("{}")
            args = [
                "register_history", "--mihomo-config", str(native), "--recorder-bin", str(recorder),
                "--recorder-config", str(recorder_config), "--id", "local-1", "--connections",
            ]
            native.write_text(f"external-controller: 0.0.0.0:{controller.port}\nsecret: '{secret}'\n")
            original_config = native.read_bytes()
            with (
                mock.patch.object(sys, "argv", args),
                mock.patch.dict(os.environ, {"UNRELATED_SECRET": "not-for-recorder"}),
                mock.patch.object(history.subprocess, "run") as child,
                redirect_stdout(io.StringIO()) as stdout,
                redirect_stderr(io.StringIO()) as stderr,
            ):
                child.return_value.returncode = 0
                self.assertEqual(history.main(), 0)
                child.assert_called_once()
                command = child.call_args.args[0]
                env = child.call_args.kwargs["env"]
                self.assertEqual(requests, [("/version", f"Bearer {secret}")])
                self.assertEqual(command[1], "add")
                self.assertIn(controller.url, command)
                self.assertIn("--connections", command)
                self.assertIn("--secret-env", command)
                self.assertNotIn(secret, repr(command))
                self.assertEqual(env["MIHOMO_CONTROLLER_SECRET"], secret)
                self.assertNotIn("UNRELATED_SECRET", env)
                self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())
                self.assertEqual(native.read_bytes(), original_config)
                self.assertEqual(recorder_config.read_text(), "{}")

                child.reset_mock()
                native.write_text(f"external-controller: 127.0.0.1:{controller.port}\nsecret: wrong\n")
                self.assertEqual(history.main(), 1)
                child.assert_not_called()
                self.assertEqual(len(requests), 2)

                native.write_text(f"external-controller: 192.0.2.1:{controller.port}\nsecret: '{secret}'\n")
                self.assertEqual(history.main(), 1)
                child.assert_not_called()
                self.assertEqual(len(requests), 2)
                self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())

    @unittest.skipUnless(os.name == "posix", "POSIX ownership boundary")
    def test_history_binding_root_cannot_replace_nonroot_config_without_owner(self):
        from types import SimpleNamespace
        with mock.patch.dict(sys.modules, {"_common": common}):
            history = _load_module("mihomo_history_owner", "skills/mihomo/scripts/register_history.py")
        import pwd

        config = mock.Mock()
        config.stat.return_value.st_uid = 1234
        with mock.patch.object(history.os, "geteuid", return_value=0):
            with self.assertRaisesRegex(history.RegistrationError, "--service-user"):
                history.service_identity(None, config)
            with mock.patch.object(pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1234, pw_gid=5678)):
                self.assertEqual(history.service_identity("recorder", config), {
                    "user": 1234, "group": 5678, "extra_groups": [], "umask": 0o077,
                })
                config.stat.return_value.st_uid = 4321
                with self.assertRaises(history.RegistrationError):
                    history.service_identity("recorder", config)

    def test_parse_pyyaml_zero_indent_listeners_and_snapshot_redacts_secret(self):
        secret = "super-secret-controller-token"
        request_count = 0

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                nonlocal request_count
                request_count += 1
                if self.headers.get("Authorization") != f"Bearer {secret}":
                    self.send_response(401)
                    self.end_headers()
                    return
                payloads = {
                    "/version": {"version": "v1.19.33-alpha-smart", "meta": True},
                    "/configs": {"mode": "rule", "mixed-port": 7890, "tun": {"enable": True, "stack": "mixed"}},
                    "/proxies": {
                        "proxies": {
                            "国外流量": {"type": "Selector", "now": "全网优选", "all": ["全网优选", "NodeA"], "alive": True},
                            "NodeA": {"type": "Shadowsocks", "alive": True},
                        }
                    },
                    "/providers/proxies": {
                        "providers": {
                            "p1": {
                                "vehicleType": "HTTP",
                                "proxies": [
                                    {
                                        "name": "NodeA",
                                        "type": "Shadowsocks",
                                        "alive": True,
                                        "history": [{"time": "2026-12-12T00:00:00Z", "delay": 85}],
                                        "extra": {
                                            "https://www.gstatic.com/generate_204": {
                                                "history": [{"time": "2026-12-12T00:00:00Z", "delay": 92}]
                                            }
                                        },
                                    }
                                ],
                            },
                            "国外流量": {
                                "vehicleType": "Compatible",
                                "proxies": [{"name": "全网优选", "type": "Smart", "alive": True}],
                            },
                        }
                    },
                    "/group/weights": {
                        "errors": {},
                        "weights": {
                            "全网优选": [
                                {"Name": "NodeA", "Rank": "MostUsed", "Weight": 90.63}
                            ],
                            "空组": None,
                        },
                    },
                    "/rules": {
                        "rules": [
                            {"type": "RULE-SET", "payload": "openai", "proxy": "AI服务"},
                            {"type": "MATCH", "payload": "", "proxy": "国外流量"},
                        ]
                    },
                    "/connections": {"uploadTotal": 10, "downloadTotal": 20, "connections": []},
                }
                body = json.dumps(payloads.get(self.path, {})).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

        # Matches PyYAML yaml.safe_dump() default zero-indent sequence output
        pyyaml_config = (
            f"external-controller: {LOOPBACK}:9090\n"
            f"secret: '{secret}'\n"
            "listeners:\n"
            "- listen: 127.0.0.1\n"
            "  name: fixed-us\n"
            "  port: 20001\n"
            "  proxy: 固定出口·美国\n"
            "  type: mixed\n"
            "mixed-port: 7890\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.yaml"
            cfg.write_text(pyyaml_config, encoding="utf-8")
            with _MockServer(Handler) as srv:
                data = snapshot.collect_snapshot(
                    controller=srv.url,
                    config_path=str(cfg),
                    include_nodes=True,
                    include_rules=True,
                )
                dumped = json.dumps(data, ensure_ascii=False)
                self.assertTrue(data["controller"]["reachable"])
                self.assertTrue(data["version"]["is_smart"])
                self.assertEqual(
                    data["listeners"],
                    [{"listen": LOOPBACK, "name": "fixed-us", "port": 20001, "proxy": "固定出口·美国", "type": "mixed"}],
                )
                self.assertIn("NOT verified traffic share", data["smart_weights"]["note"])
                self.assertEqual(data["smart_weights"]["errors"], {})
                self.assertEqual(
                    data["smart_weights"]["weights"],
                    {
                        "全网优选": [{"Name": "NodeA", "Rank": "MostUsed", "Weight": 90.63}],
                        "空组": [],
                    },
                )
                self.assertEqual(
                    data["rules_summary"]["rules"],
                    ["RULE-SET,openai,AI服务", "MATCH,国外流量"],
                )
                providers_by_name = {p["name"]: p for p in data["providers"]}
                self.assertFalse(providers_by_name["p1"]["is_internal"])
                self.assertEqual(
                    providers_by_name["p1"]["nodes"],
                    [
                        {
                            "name": "NodeA",
                            "type": "Shadowsocks",
                            "alive": True,
                            "last_delay_ms": 85,
                            "last_delay_time": "2026-12-12T00:00:00Z",
                            "cached_url_delays": {
                                "https://www.gstatic.com/generate_204": {
                                    "delay_ms": 92,
                                    "time": "2026-12-12T00:00:00Z",
                                }
                            },
                        }
                    ],
                )
                self.assertTrue(providers_by_name["国外流量"]["is_internal"])
                self.assertNotIn("nodes", providers_by_name["国外流量"])
                self.assertNotIn(secret, dumped)

                # Fail-fast on auth error: only /version should be called once
                request_count = 0
                bad = snapshot.collect_snapshot(controller=srv.url, secret_env="NONEXISTENT_ENV", config_path=None)
                self.assertFalse(bad["controller"]["reachable"])
                self.assertTrue(bad["controller"]["auth_failed"])
                self.assertEqual(request_count, 1)

    def test_probe_refuses_unverified_binding_and_non_selector(self):
        # Protected main group refused
        rc = probe.main(["egress", "--group", "国外流量", "--proxy", f"http://{LOOPBACK}:7890"])
        self.assertEqual(rc, 2)

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.yaml"
            cfg.write_text(
                "listeners:\n"
                "- name: fixed-ai\n"
                "  port: 20001\n"
                "  proxy: AI固定\n"
                "  type: mixed\n",
                encoding="utf-8",
            )
            # Wrong port (7890 does not bind to AI固定) -> refused
            rc_mismatch = probe.main(
                ["egress", "--group", "AI固定", "--proxy", f"http://{LOOPBACK}:7890", "--config", str(cfg)]
            )
            self.assertEqual(rc_mismatch, 2)

            # Non-loopback proxy host -> refused even if port matches listener
            rc_remote = probe.main(
                ["egress", "--group", "AI固定", "--proxy", "http://remote.invalid:20001", "--config", str(cfg)]
            )
            self.assertEqual(rc_remote, 2)

            # Non-Selector group -> refused
            class SmartHandler(BaseHTTPRequestHandler):
                def log_message(self, *_args):
                    pass

                def do_GET(self):
                    body = json.dumps(
                        {"proxies": {"AI固定": {"type": "Smart", "now": "Smart - Select", "all": ["A"]}}}
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)

            with _MockServer(SmartHandler) as srv:
                rc_non_sel = probe.main(
                    [
                        "egress",
                        "--group",
                        "AI固定",
                        "--proxy",
                        f"http://{LOOPBACK}:20001",
                        "--controller",
                        srv.url,
                        "--config",
                        str(cfg),
                    ]
                )
                self.assertEqual(rc_non_sel, 2)

            # Missing/invalid original_node (`now`) -> refused before switching
            class MissingNowHandler(BaseHTTPRequestHandler):
                def log_message(self, *_args):
                    pass

                def do_GET(self):
                    body = json.dumps(
                        {"proxies": {"AI固定": {"type": "Selector", "now": "", "all": ["A"]}}}
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)

            with _MockServer(MissingNowHandler) as srv:
                rc_missing_now = probe.main(
                    [
                        "egress",
                        "--group",
                        "AI固定",
                        "--proxy",
                        f"http://{LOOPBACK}:20001",
                        "--controller",
                        srv.url,
                        "--config",
                        str(cfg),
                    ]
                )
                self.assertEqual(rc_missing_now, 2)

    def test_probe_strict_proxy_ignores_no_proxy_and_blocks_redirect_bypass(self):
        received: list[str] = []
        direct_hits: list[str] = []

        class DirectTargetHandler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                direct_hits.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ip": "9.9.9.9"}')

        with _MockServer(DirectTargetHandler) as direct_srv:
            class MockProxyHandler(BaseHTTPRequestHandler):
                def log_message(self, *_args):
                    pass

                def do_GET(self):
                    received.append(self.path)
                    if self.path.endswith("/redirect"):
                        self.send_response(302)
                        self.send_header("Location", f"{direct_srv.url}/leaked")
                        self.end_headers()
                        return
                    body = json.dumps({"ip": "1.1.1.1"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)

            with _MockServer(MockProxyHandler) as proxy_srv:
                with mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"}):
                    res = probe._http_get_full("http://example.invalid/ip", proxy_srv.url, 5.0, "test-ua")
                    redir = probe._http_get_full("http://example.invalid/redirect", proxy_srv.url, 5.0, "test-ua")
        self.assertTrue(res["ok"])
        self.assertEqual(res["data"]["ip"], "1.1.1.1")
        self.assertEqual(received, ["http://example.invalid/ip", "http://example.invalid/redirect"])
        self.assertFalse(redir["ok"])
        self.assertEqual(redir["status"], 302)
        self.assertEqual(direct_hits, [])

    def test_probe_egress_verifies_restore_nonzero_on_failure_and_filters_public_ips(self):
        group_name = "固定出口 AI/测试"
        encoded_path = f"/proxies/{urllib.parse.quote(group_name, safe='')}"
        state = {"now": "Node-Orig", "fail_restore": False}
        switched: list[str] = []

        class ControllerHandler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                if self.path == "/proxies":
                    body = json.dumps(
                        {
                            "proxies": {
                                group_name: {
                                    "type": "Selector",
                                    "now": state["now"],
                                    "all": ["Node-Orig", "NestedGroup", "Node-A", "Node-B", "Node-Priv", "Node-Fail"],
                                },
                                "NestedGroup": {"type": "Smart", "now": "Smart - Select", "all": ["Node-A"]},
                            }
                        }
                    ).encode("utf-8")
                elif self.path == encoded_path:
                    body = json.dumps({"type": "Selector", "now": state["now"]}).encode("utf-8")
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def do_PUT(self):
                if self.path != encoded_path:
                    self.send_response(404)
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8")
                target = json.loads(raw)["name"]
                switched.append(target)
                if state["fail_restore"] and target == "Node-Orig":
                    self.send_response(500)
                    self.end_headers()
                    return
                state["now"] = target
                self.send_response(204)
                self.end_headers()

        def fake_http_get(_url, _proxy, _timeout, _ua):
            cur = state["now"]
            if cur in {"Node-A", "Node-B"}:
                return {"ok": True, "status": 200, "elapsed_ms": 10.0, "json_valid": True, "data": {"ip": "1.1.1.1"}, "error": None}
            if cur == "Node-Priv":
                return {"ok": True, "status": 200, "elapsed_ms": 10.0, "json_valid": True, "data": {"ip": "192.168.1.1"}, "error": None}
            return {"ok": False, "status": 500, "elapsed_ms": 50.0, "json_valid": True, "data": {"ip": "8.8.8.8"}, "error": "HTTP 500"}

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.yaml"
            cfg.write_text(
                f"listeners:\n- name: test-exit\n  port: 20002\n  proxy: {group_name}\n  type: mixed\n",
                encoding="utf-8",
            )
            with _MockServer(ControllerHandler) as srv:
                args = argparse.Namespace(
                    current_only=False,
                    group=group_name,
                    proxy=[f"http://{LOOPBACK}:20002"],
                    controller=srv.url,
                    secret_env=None,
                    config=str(cfg),
                    nodes=None,
                    match=None,
                    limit=0,
                    url="http://example.invalid/ip",
                    timeout=5.0,
                    settle_ms=0,
                    user_agent="test",
                )
                with mock.patch.object(probe, "_http_get_full", side_effect=fake_http_get):
                    result, rc = probe.exec_egress(args)
                self.assertEqual(rc, 0)
                self.assertTrue(result["restored"])
                self.assertEqual(state["now"], "Node-Orig")
                self.assertNotIn("NestedGroup", switched)
                # Private IP (192.168.1.1) and failed HTTP 500 (8.8.8.8) excluded
                self.assertEqual(result["unique_ips"], [{"ip": "1.1.1.1", "count": 2, "nodes": ["Node-A", "Node-B"]}])

                # Restore failure must return non-zero exit code
                state["fail_restore"] = True
                result_fail, rc_fail = probe.exec_egress(args)
                self.assertEqual(rc_fail, 1)
                self.assertFalse(result_fail["restored"])
                self.assertIsNotNone(result_fail["restore_error"])

    def test_probe_query_preserves_large_json_and_redacts_endpoint_credentials(self):
        long_pad = "x" * 2500

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                ip = self.path.split("?", 1)[0].rsplit("/", 1)[-1]
                body = json.dumps({"ip": ip, "score": 57, "padding": long_pad}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

        with tempfile.TemporaryDirectory() as tmpdir:
            egress_file = Path(tmpdir) / "egress.json"
            egress_file.write_text(
                json.dumps(
                    {
                        "unique_ips": [
                            {"ip": "1.1.1.1", "count": 2, "nodes": ["A", "B"]},
                            {"ip": "10.0.0.1", "count": 1, "nodes": ["LAN"]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with _MockServer(Handler) as srv:
                args = argparse.Namespace(
                    ips=None,
                    from_egress=str(egress_file),
                    endpoint=[f"mock={srv.url}/ip/{{ip}}?api_key=SECRET123"],
                    proxy=None,
                    limit=0,
                    concurrency=2,
                    timeout=5.0,
                    user_agent="test",
                )
                out, rc = probe.exec_query(args)
                self.assertEqual(rc, 0)
                self.assertEqual(out["ip_count"], 1)  # 10.0.0.1 filtered out
                self.assertEqual(out["coverage"]["mock"], {"total": 1, "http_2xx": 1, "json_ok": 1})
                self.assertNotIn("SECRET123", json.dumps(out))
                first = out["results"][0]["sources"]["mock"]
                self.assertTrue(first["json_valid"])
                self.assertEqual(len(first["data"]["padding"]), 2500)

    def test_config_permission_denied_sets_listeners_none_and_probe_resume_merges(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.yaml"
            cfg.write_text("listeners:\n- name: diag\n  port: 20099\n  proxy: 诊断出口\n  type: mixed\n", encoding="utf-8")

            with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")):
                hints = common.parse_local_config_hints(cfg)
            self.assertEqual(hints["status"], "permission_denied")
            self.assertIsNone(hints["listeners"])
            self.assertIn("Permission denied", hints["error"])

            with self.assertRaisesRegex(ValueError, "read-only ACL"):
                probe._verify_isolated_listener(
                    f"http://{LOOPBACK}:20099", "诊断出口", None, "permission_denied", hints["error"]
                )

            # Verify --resume and --retry-failed preserve checkpoint original_node ("REJECT")
            # even when the prior run was hard-killed while stuck on a mid-probe node ("Node-B"),
            # and reject mismatched proxy/URL checkpoints.
            out_file = Path(tmpdir) / "egress.json"
            out_file.write_text(
                json.dumps(
                    {
                        "mode": "isolated_group_egress",
                        "group": "诊断出口",
                        "proxy": f"http://{LOOPBACK}:20099",
                        "url": "http://example.invalid/ip",
                        "original_node": "REJECT",
                        "results": [
                            {"node": "Node-A", "ok": True, "status": 200, "elapsed_ms": 10.0, "exit_ip": "1.1.1.1", "error": None},
                            {"node": "Node-B", "ok": False, "status": None, "elapsed_ms": 5000.0, "exit_ip": None, "error": "timed out"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "belongs to proxy"):
                probe._load_prior_egress_checkpoint(
                    str(out_file), "诊断出口", f"http://{LOOPBACK}:20001", "http://example.invalid/ip"
                )
            with self.assertRaisesRegex(ValueError, "belongs to URL"):
                probe._load_prior_egress_checkpoint(
                    str(out_file), "诊断出口", f"http://{LOOPBACK}:20099", "http://other.invalid/ip"
                )

            group_name = "诊断出口"
            encoded_path = f"/proxies/{urllib.parse.quote(group_name, safe='')}"
            # Simulate prior hard-kill leaving group stuck on Node-B instead of REJECT
            state = {"now": "Node-B"}
            switched: list[str] = []

            class ResumeHandler(BaseHTTPRequestHandler):
                def log_message(self, *_args):
                    pass

                def do_GET(self):
                    if self.path == "/proxies":
                        body = json.dumps(
                            {"proxies": {group_name: {"type": "Selector", "now": state["now"], "all": ["REJECT", "Node-A", "Node-B", "Node-C"]}}}
                        ).encode("utf-8")
                    elif self.path == encoded_path:
                        body = json.dumps({"type": "Selector", "now": state["now"]}).encode("utf-8")
                    else:
                        self.send_response(404)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)

                def do_PUT(self):
                    length = int(self.headers.get("Content-Length", "0"))
                    target = json.loads(self.rfile.read(length).decode("utf-8"))["name"]
                    switched.append(target)
                    state["now"] = target
                    self.send_response(204)
                    self.end_headers()

            def fake_get(_url, _proxy, _timeout, _ua):
                ip = "2.2.2.2" if state["now"] == "Node-B" else "1.1.1.1"
                return {"ok": True, "status": 200, "elapsed_ms": 12.0, "json_valid": True, "data": {"ip": ip}, "error": None}

            with _MockServer(ResumeHandler) as srv:
                args = argparse.Namespace(
                    current_only=False,
                    group=group_name,
                    proxy=[f"http://{LOOPBACK}:20099"],
                    controller=srv.url,
                    secret_env=None,
                    config=str(cfg),
                    nodes=None,
                    match=None,
                    limit=0,
                    url="http://example.invalid/ip",
                    timeout=5.0,
                    settle_ms=0,
                    user_agent="test",
                    resume=True,
                    retry_failed=True,
                    out=str(out_file),
                )
                with mock.patch.object(probe, "_http_get_full", side_effect=fake_get):
                    merged, rc = probe.exec_egress(args)
            self.assertEqual(rc, 0)
            self.assertTrue(merged["completed"])
            self.assertTrue(merged["restored"])
            self.assertEqual(state["now"], "REJECT")
            # Node-A was already ok -> skipped; Node-B (failed) and Node-C (untested) were probed + REJECT restored
            self.assertEqual(switched, ["Node-B", "Node-C", "REJECT"])
            self.assertEqual(merged["tested_count"], 3)
            self.assertEqual(merged["resolved_count"], 3)
            self.assertEqual(
                merged["unique_ips"],
                [
                    {"ip": "1.1.1.1", "count": 2, "nodes": ["Node-A", "Node-C"]},
                    {"ip": "2.2.2.2", "count": 1, "nodes": ["Node-B"]},
                ],
            )


if __name__ == "__main__":
    unittest.main()
