"""Behavioral contract tests for mihomo-native."""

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

    def test_example_defaults_have_clean_visible_and_hidden_groups(self) -> None:
        for name, cfg in self.rendered.items():
            visible = [g["name"] for g in cfg["proxy-groups"] if not g.get("hidden", False)]
            hidden = [g for g in cfg["proxy-groups"] if g.get("hidden", False)]
            self.assertEqual(visible, ["国外流量", "AI"], f"{name}: unexpected visible groups")
            self.assertEqual(
                [g["name"] for g in hidden],
                ["全网优选", "香港优选", "日本优选", "新加坡优选", "美国优选"],
            )
            for g in hidden:
                self.assertEqual(g.get("empty-fallback"), "REJECT")
            self.assertNotIn("listeners", cfg)
            self.assertNotIn("RULE-SET,ads,REJECT", cfg["rules"])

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
        bad_reserve_only = copy.deepcopy(self.spec)
        bad_reserve_only["roles"]["automatic"] = []
        bad_reserve_only["roles"]["manual"] = []
        bad_reserve_only["roles"]["reserve"] = ["provider-c"]
        with self.assertRaises(ValueError):
            render.validate_spec(bad_reserve_only)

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
            ("RULE-SET,openai,AI", "AND,((RULE-SET,openai),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,anthropic,AI", "AND,((RULE-SET,anthropic),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,ai-non-cn,AI", "AND,((RULE-SET,ai-non-cn),(NETWORK,UDP)),REJECT"),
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
            self.assertNotIn("listeners", cfg)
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
        self.assertEqual([g["name"] for g in visible], ["国外流量", "AI"])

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

        self.assertEqual(by_name["AI"]["type"], "select")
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


    def test_minimal_single_provider_and_pure_manual_modes(self) -> None:
        # Minimal single automatic provider: 1 visible group (`国外流量`), 1 hidden group (`全网优选`), unused optional .mrs pruned
        single = copy.deepcopy(self.spec)
        single["providers"] = {"provider-a": single["providers"]["provider-a"]}
        single["roles"] = {"automatic": ["provider-a"], "manual": [], "reserve": []}
        single.pop("regions", None)
        single.pop("services", None)
        single.pop("fixed-egress", None)
        cfg = render.render_device("linux", single)
        visible = [g for g in cfg["proxy-groups"] if not g.get("hidden", False)]
        hidden = [g for g in cfg["proxy-groups"] if g.get("hidden", False)]
        self.assertEqual([g["name"] for g in visible], ["国外流量"])
        self.assertEqual([g["name"] for g in hidden], ["全网优选"])
        self.assertEqual(visible[0]["proxies"], ["全网优选", "DIRECT"])
        self.assertNotIn("use", visible[0])
        for unused in ("openai", "anthropic", "youtube", "google", "ai-non-cn", "tiktok", "ads"):
            self.assertNotIn(unused, cfg["rule-providers"])
        for core_rp in ("private", "google-cn", "cn-domain", "cn-ip"):
            self.assertIn(core_rp, cfg["rule-providers"])

        # Single-region HK provider
        single_hk = copy.deepcopy(single)
        single_hk["regions"] = ["hk"]
        hk_cfg = render.render_device("linux", single_hk)
        self.assertEqual(
            [g["name"] for g in hk_cfg["proxy-groups"] if g.get("hidden", False)],
            ["全网优选", "香港优选"],
        )

        # Pure manual / self-hosted static provider: zero auto groups, `国外流量` uses manual directly with empty-fallback: REJECT
        manual_only = copy.deepcopy(self.spec)
        manual_only["providers"] = {"provider-b": manual_only["providers"]["provider-b"]}
        manual_only["roles"] = {"automatic": [], "manual": ["provider-b"], "reserve": []}
        manual_only["regions"] = ["hk", "jp"]
        manual_only["services"] = {}
        m_cfg = render.render_device("linux", manual_only)
        self.assertEqual([g for g in m_cfg["proxy-groups"] if g.get("hidden", False)], [])
        m_vis = [g for g in m_cfg["proxy-groups"] if not g.get("hidden", False)]
        self.assertEqual([g["name"] for g in m_vis], ["国外流量"])
        self.assertEqual(m_vis[0]["use"], ["provider-b"])
        self.assertEqual(m_vis[0]["empty-fallback"], "REJECT")
        self.assertNotIn("proxies", m_vis[0])
        self.assertNotIn("url", m_vis[0])
        self.assertNotIn("interval", m_vis[0])

    def test_main_proxy_group_honors_default_selected(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["default-selected"] = {"国外流量": "日本优选", "AI": "[ProviderB] JP-01"}
        cfg = render.render_device("linux", spec)
        by_name = {g["name"]: g for g in cfg["proxy-groups"]}
        self.assertEqual(by_name["国外流量"]["default-selected"], "日本优选")
        self.assertEqual(by_name["AI"]["default-selected"], "[ProviderB] JP-01")

    def test_device_override_clears_inherited_services_and_fixed_egress(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["services"] = {"ai": True, "youtube": {"target": "香港优选"}}
        spec["fixed-egress"] = [{"name": "固定出口-A", "port": 20001}]
        spec["devices"]["gateway-home"]["services"] = {}
        spec["devices"]["gateway-home"]["fixed-egress"] = []
        spec["devices"]["linux"]["services"] = {"youtube": False}

        gw_cfg = render.render_device("gateway-home", spec)
        self.assertEqual(
            [g["name"] for g in gw_cfg["proxy-groups"] if not g.get("hidden", False)],
            ["国外流量"],
        )
        self.assertNotIn("listeners", gw_cfg)
        self.assertNotIn("RULE-SET,youtube,香港优选", gw_cfg["rules"])

        linux_cfg = render.render_device("linux", spec)
        self.assertEqual(
            [g["name"] for g in linux_cfg["proxy-groups"] if not g.get("hidden", False)],
            ["国外流量", "AI", "固定出口-A"],
        )
        self.assertEqual(len(linux_cfg["listeners"]), 1)
        self.assertEqual(linux_cfg["listeners"][0]["port"], 20001)
        self.assertNotIn("RULE-SET,youtube,香港优选", linux_cfg["rules"])

    def test_google_without_youtube_prevents_google_mrs_swallowing_youtube(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["services"] = {"google": True}
        cfg = render.render_device("linux", spec)
        rules = cfg["rules"]
        self.assertLess(rules.index("RULE-SET,google-cn,DIRECT"), rules.index("RULE-SET,youtube,国外流量"))
        self.assertLess(rules.index("RULE-SET,youtube,国外流量"), rules.index("RULE-SET,google,Google"))
        self.assertIn("youtube", cfg["rule-providers"])
        self.assertIn("google", cfg["rule-providers"])

    def test_macos_dns_override_preserved_and_meta_keys_stripped(self) -> None:
        cfg = self.rendered["macos"]
        policy = cfg["dns"]["nameserver-policy"]
        self.assertEqual(policy["rule-set:private"], ["dhcp://en0"])
        self.assertIn("rule-set:openai", policy)
        for name, rendered_cfg in self.rendered.items():
            for meta_key in render.DEVICE_META_KEYS:
                self.assertNotIn(meta_key, rendered_cfg, f"{name}: meta key {meta_key} leaked")

    def test_extra_proxy_groups_appends_native_and_blocks_probe_leaks(self) -> None:
        ok_spec = copy.deepcopy(self.spec)
        ok_spec["devices"]["linux"]["extra-proxy-groups"] = [
            {"name": "Game-Select", "type": "select", "proxies": ["香港优选", "DIRECT"]}
        ]
        ok_cfg = render.render_device("linux", ok_spec)
        self.assertIn("Game-Select", [g["name"] for g in ok_cfg["proxy-groups"]])

        dup_spec = copy.deepcopy(self.spec)
        dup_spec["devices"]["linux"]["extra-proxy-groups"] = [
            {"name": "国外流量", "type": "select", "proxies": ["DIRECT"]}
        ]
        with self.assertRaises(ValueError):
            render.render_device("linux", dup_spec)

        for bad_group in (
            {"name": "Bad-Auto", "type": "url-test", "use": ["provider-b"], "url": "https://www.cloudflare.com/robots.txt", "interval": 300},
            {"name": "Bad-All", "type": "url-test", "include-all-providers": True, "url": "https://www.cloudflare.com/robots.txt", "interval": 300},
        ):
            bad_spec = copy.deepcopy(self.spec)
            bad_spec["devices"]["linux"]["extra-proxy-groups"] = [bad_group]
            with self.assertRaises(ValueError):
                render.validate_spec(bad_spec)

    def test_maintainer_multi_provider_equivalence_regression(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["regions"] = ["hk", "jp", "sg", "us"]
        spec["services"] = {
            "claude": True,
            "google": {"auto-fallback": True},
            "openai": {"auto-fallback": {"filter": "jp"}},
            "ai-general": True,
            "youtube": {"target": "香港优选"},
            "tiktok": {"target": "日本优选"},
        }
        spec["fixed-egress"] = [
            {"name": "固定出口-1", "port": 20001},
            {"name": "固定出口-2", "port": 20081, "filter": "jp"},
            {"name": "固定出口-3", "port": 20049, "filter": "us"},
        ]
        spec["devices"]["gateway-home"]["fixed-egress"] = []
        spec["devices"]["gateway-home"]["enable-ads-rule"] = True

        linux_cfg = render.render_device("linux", spec)
        gw_cfg = render.render_device("gateway-home", spec)

        self.assertEqual(
            [g["name"] for g in linux_cfg["proxy-groups"] if not g.get("hidden", False)],
            ["国外流量", "Claude", "Google", "ChatGPT/Codex", "AI普通服务", "固定出口-1", "固定出口-2", "固定出口-3"],
        )
        self.assertEqual(
            [g["name"] for g in gw_cfg["proxy-groups"] if not g.get("hidden", False)],
            ["国外流量", "Claude", "Google", "ChatGPT/Codex", "AI普通服务"],
        )
        self.assertEqual(len([g for g in linux_cfg["proxy-groups"] if g.get("hidden", False)]), 7)

        by_name = {g["name"]: g for g in linux_cfg["proxy-groups"]}
        self.assertNotIn("interval", by_name["ChatGPT自动"])
        self.assertNotIn("interval", by_name["Google自动"])
        self.assertEqual(by_name["Claude"]["use"], ["provider-b"])
        self.assertEqual(len(linux_cfg["listeners"]), 3)
        self.assertNotIn("listeners", gw_cfg)

        rules = linux_cfg["rules"]
        self.assertLess(rules.index("RULE-SET,google-cn,DIRECT"), rules.index("RULE-SET,youtube,香港优选"))
        self.assertLess(rules.index("RULE-SET,youtube,香港优选"), rules.index("RULE-SET,google,Google"))
        self.assertIn("RULE-SET,tiktok,日本优选", rules)
        self.assertIn("RULE-SET,ads,REJECT", gw_cfg["rules"])
        self.assertNotIn("RULE-SET,ads,REJECT", rules)

        for main_rule, udp_guard in (
            ("RULE-SET,openai,ChatGPT/Codex", "AND,((RULE-SET,openai),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,google,Google", "AND,((RULE-SET,google),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,anthropic,Claude", "AND,((RULE-SET,anthropic),(NETWORK,UDP)),REJECT"),
            ("RULE-SET,ai-non-cn,AI普通服务", "AND,((RULE-SET,ai-non-cn),(NETWORK,UDP)),REJECT"),
        ):
            self.assertEqual(rules[rules.index(main_rule) + 1], udp_guard)

        dns_policy = linux_cfg["dns"]["nameserver-policy"]
        self.assertEqual(
            dns_policy["rule-set:youtube"],
            ["https://1.1.1.1/dns-query#香港优选", "https://1.0.0.1/dns-query#香港优选"],
        )


if __name__ == "__main__":
    unittest.main()
