"""Use the actual downloaded CI Mihomo binary with an isolated neutral local fixture."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import render


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def proxy(label):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = label.encode()
            self.send_response(200)
            self.send_header("Content-Length", len(body))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(binary):
    a, b = proxy("baseline"), proxy("override")
    with tempfile.TemporaryDirectory(prefix="native-route-fixture-") as folder:
        home = Path(folder)
        controller, mixed = port(), port()
        slots_dir = home / "route-overrides" / "slots"
        slots_dir.mkdir(parents=True)
        spec = copy.deepcopy(render.load_yaml(render.ROOT / "devices.example.yaml"))
        spec["devices"]["linux"].update({"route-overrides": {"static-slots": 1, "provider-slots": 1}, "external-controller": f"127.0.0.1:{controller}", "proxies": [{"name": "node-b", "type": "http", "server": "127.0.0.1", "port": b.server_port}]})
        manifest = {}
        rendered = render.render_device("linux", spec, route_manifest=manifest)
        # Only generated slots plus two local fake proxies. No WAN, DNS, real subscriptions or TUN.
        static = next(slot for slot in manifest["slots"] if slot["provider"] is None)
        provider = next(slot for slot in manifest["slots"] if slot["provider"] is not None)
        selected = [static, provider]
        (home / "provider.yaml").write_text(yaml.safe_dump({"proxies": [{"name": "provider-b", "type": "http", "server": "127.0.0.1", "port": b.server_port}]}))
        config = {
            "mode": "rule", "log-level": "error", "mixed-port": mixed, "allow-lan": False,
            "external-controller": f"127.0.0.1:{controller}", "profile": {"store-selected": True},
            "proxies": [{"name": "node-a", "type": "http", "server": "127.0.0.1", "port": a.server_port}, *rendered["proxies"]],
            "proxy-providers": {provider["provider"]: {"type": "file", "path": "./provider.yaml", "health-check": {"enable": False}}},
            "proxy-groups": [g for g in rendered["proxy-groups"] if g["name"] in {s["group"] for s in selected}],
            "rule-providers": {s["ruleProvider"]: rendered["rule-providers"][s["ruleProvider"]] for s in selected},
            "rules": [f"RULE-SET,{s['ruleProvider']},{s['group']}" for s in selected] + ["MATCH,node-a"],
        }
        (home / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True))
        for s in selected:
            (home / "route-overrides" / s["file"]).write_text("payload: []\n")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def api(path, method="GET", data=None):
            req = urllib.request.Request(f"http://127.0.0.1:{controller}" + path, data=None if data is None else json.dumps(data).encode(), method=method, headers={"Content-Type": "application/json"})
            with opener.open(req, timeout=2) as response:
                content = response.read()
                return json.loads(content) if content else None

        def fetch(domain):
            with socket.create_connection(("127.0.0.1", mixed), 2) as client:
                client.sendall(f"GET http://{domain}/ HTTP/1.1\r\nHost: {domain}\r\nConnection: close\r\n\r\n".encode())
                data = b""
                while part := client.recv(4096):
                    data += part
                return data.split(b"\r\n\r\n", 1)[1].decode()

        def start():
            proc = subprocess.Popen([binary, "-d", str(home)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(60):
                if proc.poll() is not None:
                    raise AssertionError("isolated Mihomo exited")
                try:
                    api("/version")
                    return proc
                except OSError:
                    time.sleep(.1)
            proc.terminate()
            proc.wait(timeout=5)
            raise AssertionError("isolated controller unavailable")

        def update(slot, domain=None):
            path = home / "route-overrides" / slot["file"]
            tmp = path.with_suffix(".new")
            tmp.write_text("payload: []\n" if domain is None else f"payload:\n  - DOMAIN,{domain}\n")
            os.replace(tmp, path)
            api("/providers/rules/" + slot["ruleProvider"], "PUT")
            assert api("/providers/rules")["providers"][slot["ruleProvider"]]["ruleCount"] == (0 if domain is None else 1)

        proc = start()
        try:
            assert fetch("route-fixture.invalid") == "baseline"
            for slot, node in ((static, "node-b"), (provider, "provider-b")):
                api("/proxies/" + slot["group"], "PUT", {"name": node})
                assert api("/proxies/" + slot["group"])["now"] == node
                update(slot, "route-fixture.invalid")
                assert fetch("route-fixture.invalid") == "override"
                assert fetch("other-fixture.invalid") == "baseline"
                update(slot)
                assert fetch("route-fixture.invalid") == "baseline"
            # Scheduler's offline pre-start operation must clear payload, not trust cached selection.
            update(static, "route-fixture.invalid")
        finally:
            proc.terminate()
            proc.wait(timeout=5)
        (home / "route-overrides" / static["file"]).write_text("payload: []\n")
        proc = start()
        try:
            assert fetch("route-fixture.invalid") == "baseline"
        finally:
            proc.terminate()
            proc.wait(timeout=5)
    a.shutdown()
    b.shutdown()
    print("native route slots: baseline, static and provider selector, scoped add/clear, prestart empty passed")


if __name__ == "__main__":
    main(str(Path(sys.argv[1]).resolve()))
