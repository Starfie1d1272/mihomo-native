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

    def test_desktop_core_smart_switches_only_region_groups(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["devices"]["linux"]["core"] = "smart"
        spec["devices"]["linux"]["region-group-defaults"] = {"policy-priority": "IEPL:1.15"}
        cfg = render.render_device("linux", spec)

        self.assertNotIn("core", cfg)
        self.assertIs(cfg["lgbm-auto-update"], False)

        visible = [g for g in cfg["proxy-groups"] if not g.get("hidden", False)]
        self.assertEqual(len(visible), 8)

        by_name = {g["name"]: g for g in cfg["proxy-groups"]}
        for region_name in ("全网优选", "香港优选", "日本优选", "新加坡优选", "美国优选"):
            g = by_name[region_name]
            self.assertEqual(g["type"], "smart")
            self.assertIs(g["prefer-asn"], True)
            self.assertIs(g["uselightgbm"], False)
            self.assertIs(g["collectdata"], False)
            self.assertEqual(g["empty-fallback"], "REJECT")
            self.assertEqual(g["policy-priority"], "IEPL:1.15")
            self.assertEqual(g["use"], spec["roles"]["automatic"])

        self.assertEqual(by_name["Claude"]["type"], "select")
        self.assertEqual(by_name["Claude"]["use"], spec["roles"]["manual"])
        self.assertEqual(by_name["ChatGPT自动"]["type"], "fallback")
        self.assertEqual(by_name["Google自动"]["type"], "fallback")
        self.assertEqual(cfg["rules"], self.rendered["linux"]["rules"])

    def test_gateway_core_standard_strips_smart_fields(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["devices"]["gateway-home"]["core"] = "standard"
        cfg = render.render_device("gateway-home", spec)

        self.assertNotIn("core", cfg)
        self.assertNotIn("lgbm-auto-update", cfg)
        by_name = {g["name"]: g for g in cfg["proxy-groups"]}
        for region_name in ("全网优选", "香港优选", "日本优选", "新加坡优选", "美国优选"):
            g = by_name[region_name]
            self.assertEqual(g["type"], "url-test")
            for smart_key in ("prefer-asn", "uselightgbm", "collectdata", "policy-priority"):
                self.assertNotIn(smart_key, g)

    def test_validate_spec_rejects_invalid_core(self) -> None:
        bad_core = copy.deepcopy(self.spec)
        bad_core["devices"]["linux"]["core"] = "invalid-core"
        with self.assertRaises(ValueError):
            render.validate_spec(bad_core)

    def test_validate_spec_rejects_core_and_override_conflicts(self) -> None:
        conflict_type_std = copy.deepcopy(self.spec)
        conflict_type_std["devices"]["linux"]["core"] = "standard"
        conflict_type_std["devices"]["linux"]["region-group-defaults"] = {"type": "smart"}
        with self.assertRaises(ValueError):
            render.validate_spec(conflict_type_std)

        conflict_type_smart = copy.deepcopy(self.spec)
        conflict_type_smart["devices"]["linux"]["core"] = "smart"
        conflict_type_smart["devices"]["linux"]["region-group-defaults"] = {"type": "url-test"}
        with self.assertRaises(ValueError):
            render.validate_spec(conflict_type_smart)

        conflict_group_opt = copy.deepcopy(self.spec)
        conflict_group_opt["devices"]["linux"]["region-group-defaults"] = {"prefer-asn": True}
        with self.assertRaises(ValueError):
            render.validate_spec(conflict_group_opt)

        conflict_top_opt = copy.deepcopy(self.spec)
        conflict_top_opt["devices"]["linux"]["lgbm-update-interval"] = 48
        with self.assertRaises(ValueError):
            render.validate_spec(conflict_top_opt)

        conflict_profile_opt = copy.deepcopy(self.spec)
        conflict_profile_opt["devices"]["linux"]["profile"] = {"smart-collector-size": 50}
        with self.assertRaises(ValueError):
            render.validate_spec(conflict_profile_opt)

    def test_validate_spec_rejects_pool_bypass_and_null_overrides(self) -> None:
        for bad_override in (
            None,
            {"type": None},
            {"include-all": True},
            {"include-all-providers": True},
            {"include-all-proxies": True},
            {"proxies": ["DIRECT"]},
        ):
            with self.subTest(region_group_defaults=bad_override):
                bad = copy.deepcopy(self.spec)
                bad["devices"]["linux"]["core"] = "smart"
                bad["devices"]["linux"]["region-group-defaults"] = bad_override
                with self.assertRaises(ValueError):
                    render.validate_spec(bad)

    def test_standard_vs_smart_keeps_non_region_config_identical(self) -> None:
        region_names = {"全网优选", "香港优选", "日本优选", "新加坡优选", "美国优选"}
        for target in ("linux", "gateway-home"):
            spec_std = copy.deepcopy(self.spec)
            spec_smart = copy.deepcopy(self.spec)
            spec_std["devices"][target]["core"] = "standard"
            spec_smart["devices"][target]["core"] = "smart"
            cfg_std = render.render_device(target, spec_std)
            cfg_smart = render.render_device(target, spec_smart)

            non_region_std = [g for g in cfg_std["proxy-groups"] if g["name"] not in region_names]
            non_region_smart = [g for g in cfg_smart["proxy-groups"] if g["name"] not in region_names]
            self.assertEqual(non_region_std, non_region_smart, f"{target}: non-region groups diverged")

            stripped_std = {k: v for k, v in cfg_std.items() if k not in ("proxy-groups", "lgbm-auto-update")}
            stripped_smart = {k: v for k, v in cfg_smart.items() if k not in ("proxy-groups", "lgbm-auto-update")}
            self.assertEqual(stripped_std, stripped_smart, f"{target}: top-level config diverged")

            smart_region = next(g for g in cfg_smart["proxy-groups"] if g["name"] == "全网优选")
            for key, expected in (
                ("timeout", 5000),
                ("max-failed-times", 3),
                ("expected-status", 200),
                ("tolerance", 50),
                ("interval", 300),
                ("lazy", True),
            ):
                self.assertEqual(smart_region[key], expected, f"{target}: Smart region missing {key}={expected}")


if __name__ == "__main__":
    unittest.main()
