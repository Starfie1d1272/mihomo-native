"""Behavioral contract tests for mihomo-unified-config."""

from __future__ import annotations

import copy
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import render  # noqa: E402


class TestMihomoUnifiedConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = render.load_yaml(ROOT / "devices.example.yaml")
        cls.rendered = {
            name: render.render_device(name, cls.spec)
            for name in cls.spec["devices"]
        }

    def test_find_process_mode_is_string_off_not_boolean(self) -> None:
        for name, cfg in self.rendered.items():
            self.assertIsInstance(
                cfg["find-process-mode"],
                str,
                f"{name}: find-process-mode must be a string, not bool",
            )
            self.assertEqual(cfg["find-process-mode"], "off")

    def test_visible_group_counts(self) -> None:
        for name, cfg in self.rendered.items():
            visible = [g for g in cfg["proxy-groups"] if not g.get("hidden", False)]
            kind = self.spec["devices"][name]["kind"]
            expected = 8 if kind == "client" else 5
            self.assertEqual(
                len(visible),
                expected,
                f"{name} ({kind}) expected {expected} visible groups, got {[g['name'] for g in visible]}",
            )

    def test_all_hidden_auto_groups_set_empty_fallback_reject(self) -> None:
        for name, cfg in self.rendered.items():
            hidden = [g for g in cfg["proxy-groups"] if g.get("hidden", False)]
            self.assertEqual(len(hidden), 7, f"{name} expected 7 hidden auto groups")
            for g in hidden:
                self.assertEqual(
                    g.get("empty-fallback"),
                    "REJECT",
                    f"{name}: hidden group {g['name']} must set empty-fallback: REJECT",
                )

    def test_manual_and_reserve_providers_have_no_healthcheck_leak(self) -> None:
        manual_reserve = set(self.spec["roles"].get("manual", [])) | set(
            self.spec["roles"].get("reserve", [])
        )
        for name, cfg in self.rendered.items():
            for p_name in manual_reserve:
                hc = cfg["proxy-providers"][p_name].get("health-check", {})
                self.assertFalse(hc.get("enable", False), f"{name}: {p_name} must disable health-check")
            for g in cfg["proxy-groups"]:
                if g.get("type") == "select" and any(u in manual_reserve for u in g.get("use", [])):
                    self.assertNotIn("url", g, f"{name}: select group {g['name']} must not declare url")
                    self.assertNotIn("interval", g, f"{name}: select group {g['name']} must not declare interval")

    def test_validate_spec_rejects_contract_violations(self) -> None:
        bad_missing_manual = copy.deepcopy(self.spec)
        bad_missing_manual["roles"]["manual"] = []
        with self.assertRaises(ValueError):
            render.validate_spec(bad_missing_manual)

        bad_unknown_provider = copy.deepcopy(self.spec)
        bad_unknown_provider["roles"]["reserve"] = ["nonexistent"]
        with self.assertRaises(ValueError):
            render.validate_spec(bad_unknown_provider)

        bad_healthcheck = copy.deepcopy(self.spec)
        bad_healthcheck["providers"]["provider-b"]["health-check"] = {"enable": True}
        with self.assertRaises(ValueError):
            render.validate_spec(bad_healthcheck)

    def test_ai_conditional_udp_guards_immediately_follow_service_rules(self) -> None:
        guarded = [
            ("RULE-SET,openai,ChatGPT/Codex", "AND,((RULE-SET,openai),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,google,Google", "AND,((RULE-SET,google),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,anthropic,Claude", "AND,((RULE-SET,anthropic),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,ai-non-cn,AI普通服务", "AND,((RULE-SET,ai-non-cn),(NETWORK,UDP)),REJECT"),
        ]
        for name, cfg in self.rendered.items():
            rules = cfg["rules"]
            for main_rule, udp_guard in guarded:
                self.assertIn(main_rule, rules, f"{name} missing {main_rule}")
                idx = rules.index(main_rule)
                self.assertEqual(
                    rules[idx + 1],
                    udp_guard,
                    f"{name}: {udp_guard} must immediately follow {main_rule}",
                )

    def test_youtube_precedes_google_and_google_cn_precedes_youtube(self) -> None:
        for name, cfg in self.rendered.items():
            rules = cfg["rules"]
            self.assertLess(rules.index("RULE-SET,google-cn,DIRECT"), rules.index("RULE-SET,youtube,香港优选"))
            self.assertLess(rules.index("RULE-SET,youtube,香港优选"), rules.index("RULE-SET,google,Google"))

    def test_cn_download_rules_present_before_cn_domain_and_match(self) -> None:
        required_direct = [
            "RULE-SET,steam-cn,DIRECT",
            "RULE-SET,game-download-cn,DIRECT",
            "RULE-SET,nvidia-cn,DIRECT",
            "RULE-SET,microsoft-cn,DIRECT",
            "RULE-SET,apple-cn,DIRECT",
        ]
        for name, cfg in self.rendered.items():
            rules = cfg["rules"]
            cn_idx = rules.index("RULE-SET,cn-domain,DIRECT")
            for r in required_direct:
                self.assertIn(r, rules, f"{name} missing {r}")
                self.assertLess(rules.index(r), cn_idx, f"{name}: {r} should precede cn-domain")
            self.assertEqual(rules[-1], "MATCH,国外流量")

    def test_desktop_clients_use_native_mips_fake_ip_and_restricted_cors(self) -> None:
        for name in ("linux", "windows", "macos"):
            cfg = self.rendered[name]
            self.assertEqual(cfg["tun"]["stack"], "mips")
            self.assertEqual(cfg["dns"]["enhanced-mode"], "fake-ip")
            self.assertTrue(cfg["dns"]["direct-nameserver-follow-policy"])
            self.assertEqual(len(cfg["listeners"]), 3)
            cors = cfg["external-controller-cors"]
            self.assertFalse(cors["allow-private-network"])
            self.assertEqual(cors["allow-origins"], ["http://127.0.0.1:9090", "http://localhost:9090"])

        self.assertEqual(self.rendered["linux"]["tun"]["dns-mode"], "hijack")
        self.assertTrue(self.rendered["linux"]["tun"]["auto-redirect"])
        self.assertEqual(self.rendered["windows"]["tun"]["dns-mode"], "hijack")
        self.assertEqual(self.rendered["macos"]["tun"]["dns-mode"], "native")

    def test_gateways_use_smart_and_have_no_client_listeners(self) -> None:
        for name in ("gateway-home", "gateway-dorm"):
            cfg = self.rendered[name]
            self.assertNotIn("listeners", cfg)
            region_group = next(g for g in cfg["proxy-groups"] if g["name"] == "全网优选")
            self.assertEqual(region_group["type"], "smart")
            self.assertNotIn("policy-priority", region_group)


if __name__ == "__main__":
    unittest.main()
