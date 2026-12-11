from __future__ import annotations

import argparse
import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


snapshot = _load_module("mihomo_snapshot", "skills/mihomo/scripts/snapshot.py")
probe = _load_module("mihomo_probe", "skills/mihomo/scripts/probe.py")


class _MockServer:
    def __init__(self, handler_cls):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class SkillScriptsTests(unittest.TestCase):
    def test_snapshot_read_only_and_redacts_secret(self):
        secret = "super-secret-controller-token"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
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
                            "p1": {"vehicleType": "HTTP", "proxies": [{"name": "NodeA"}], "updatedAt": "2026-12-11T00:00:00Z"}
                        }
                    },
                    "/group/weights": {"全网优选": {"NodeA": 100}},
                    "/connections": {
                        "uploadTotal": 1024,
                        "downloadTotal": 2048,
                        "connections": [{"rule": "GEOSITE", "rulePayload": "google", "chains": ["NodeA", "国外流量"]}],
                    },
                }
                body = json.dumps(payloads.get(self.path, {})).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.yaml"
            cfg.write_text(
                f"external-controller: 127.0.0.1:9090\n"
                f"secret: '{secret}'\n"
                f"listeners:\n"
                f"  - name: ai-us\n"
                f"    type: mixed\n"
                f"    port: 7891\n"
                f"    proxy: AI固定\n",
                encoding="utf-8",
            )
            with _MockServer(Handler) as srv:
                data = snapshot.collect_snapshot(controller=srv.url, config_path=str(cfg))
                dumped = json.dumps(data, ensure_ascii=False)
                self.assertTrue(data["controller"]["reachable"])
                self.assertTrue(data["controller"]["secret_used"])
                self.assertTrue(data["version"]["is_smart"])
                self.assertEqual(len(data["groups"]), 1)
                self.assertEqual(data["listeners"][0]["port"], 7891)
                self.assertIn("NOT verified traffic share", data["smart_weights"]["note"])
                self.assertNotIn(secret, dumped)

    def test_probe_refuses_protected_main_group(self):
        rc = probe.main(["egress", "--group", "国外流量", "--proxy", "http://127.0.0.1:7891"])
        self.assertEqual(rc, 2)

    def test_probe_egress_url_encodes_restores_on_error_and_deduplicates(self):
        group_name = "固定出口 AI/测试"
        encoded_path = f"/proxies/{urllib.parse.quote(group_name, safe='')}"
        switched: list[str] = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                if self.path == "/proxies":
                    body = json.dumps(
                        {
                            "proxies": {
                                group_name: {
                                    "type": "Selector",
                                    "now": "Node-Orig",
                                    "all": ["Node-A", "Node-B", "Node-C"],
                                }
                            }
                        }
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)

            def do_PUT(self):
                if self.path == encoded_path:
                    length = int(self.headers.get("Content-Length", "0"))
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    switched.append(payload["name"])
                    self.send_response(204)
                    self.end_headers()
                else:
                    self.send_response(404)
                    self.end_headers()

        def fake_http_get(_url, _proxy, _timeout, _ua):
            current = switched[-1]
            if current in {"Node-A", "Node-B"}:
                return {"ok": True, "status": 200, "elapsed_ms": 12.0, "json_valid": True, "data": {"ip": "1.1.1.1"}, "error": None}
            return {"ok": False, "status": None, "elapsed_ms": 8000.0, "json_valid": False, "data": None, "error": "timeout"}

        with _MockServer(Handler) as srv:
            args = argparse.Namespace(
                current_only=False,
                group=group_name,
                allow_main_group=False,
                proxy=["http://127.0.0.1:7891"],
                controller=srv.url,
                secret_env=None,
                config=None,
                nodes=None,
                match=None,
                limit=0,
                url="https://api.ipquery.io/?format=json",
                timeout=5.0,
                settle_ms=0,
                user_agent="test",
            )
            with mock.patch.object(probe, "_http_get_full", side_effect=fake_http_get):
                result = probe.run_egress(args)
            self.assertTrue(result["restored"])
            self.assertEqual(switched[-1], "Node-Orig")
            self.assertEqual(result["resolved_count"], 2)
            self.assertEqual(result["unique_ips"], [{"ip": "1.1.1.1", "count": 2, "nodes": ["Node-A", "Node-B"]}])

            # Verify finally restores even on unexpected mid-loop exception
            switched.clear()
            with mock.patch.object(probe, "_http_get_full", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    probe.run_egress(args)
            self.assertEqual(switched[-1], "Node-Orig")

    def test_probe_query_preserves_large_json_without_truncation(self):
        long_pad = "x" * 2500

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                ip = self.path.rsplit("/", 1)[-1]
                payload = {"ip": ip, "score": 57, "factors": [{"reason": "datacenter", "delta": -35}], "padding": long_pad}
                body = json.dumps(payload).encode("utf-8")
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
                            {"ip": "8.8.8.8", "count": 1, "nodes": ["C"]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with _MockServer(Handler) as srv:
                args = argparse.Namespace(
                    ips=None,
                    from_egress=str(egress_file),
                    endpoint=[f"mock={srv.url}/ip/{{ip}}"],
                    proxy=None,
                    limit=0,
                    concurrency=2,
                    delay_ms=0,
                    timeout=5.0,
                    user_agent="test",
                )
                out = probe.run_query(args)
                self.assertEqual(out["coverage"]["mock"], {"total": 2, "http_2xx": 2, "json_ok": 2})
                first = out["results"][0]["sources"]["mock"]
                self.assertTrue(first["json_valid"])
                self.assertEqual(first["data"]["score"], 57)
                self.assertEqual(len(first["data"]["padding"]), 2500)


if __name__ == "__main__":
    unittest.main()
