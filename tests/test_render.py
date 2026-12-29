"""Behavioral contract tests for mihomo-native."""

from __future__ import annotations

import copy
import hashlib
import tempfile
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

    def test_opt_in_route_override_slots_are_isolated_and_stable(self) -> None:
        spec = copy.deepcopy(self.spec)
        name = "linux"
        device = spec["devices"][name]
        device["route-overrides"] = {}
        device["proxies"] = [{"name": "fixture node", "type": "http", "server": "127.0.0.1", "port": 12345}]
        manifest = {}
        cfg = render.render_device(name, spec, route_manifest=manifest)
        baseline = self.rendered[name]
        slots = manifest["slots"]
        self.assertEqual(len(slots), 2 * len(spec["providers"]) + 2)
        self.assertEqual(cfg["rules"][:2], baseline["rules"][:2])
        self.assertEqual(cfg["rules"][2 + len(slots):], baseline["rules"][2:])
        self.assertEqual(cfg["proxy-groups"][:-len(slots)], baseline["proxy-groups"])
        for slot, group in zip(slots, cfg["proxy-groups"][-len(slots):]):
            self.assertEqual(group["name"], slot["group"])
            self.assertEqual(group["type"], "select")
            self.assertTrue(group["hidden"])
            self.assertEqual(group["proxies"][0], "REJECT")
            self.assertNotIn("interval", group)
            self.assertNotIn("url", group)
            self.assertEqual(cfg["rule-providers"][slot["ruleProvider"]]["path"], "./route-overrides/" + slot["file"])
            if slot["provider"] is not None:
                self.assertEqual(group["use"], [slot["provider"]])
                self.assertNotIn("staticNodes", slot)
            else:
                self.assertEqual(slot["staticNodes"], ["DIRECT", "fixture node"])
        spec["providers"] = dict(reversed(list(spec["providers"].items())))
        again = {}
        render.render_device(name, spec, route_manifest=again)
        self.assertEqual(manifest, again)
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "candidate.yaml"
            self.assertEqual(render.write_config_atomic(path, name, cfg), hashlib.sha256(path.read_bytes()).hexdigest())

    def test_route_override_invalid_scope_and_capacity(self) -> None:
        for options in (None, {"provider-slots": 33}, {"static-slots": True}, {"unknown": 1}):
            spec = copy.deepcopy(self.spec)
            spec["devices"]["linux"]["route-overrides"] = options
            with self.assertRaises(ValueError):
                render.render_device("linux", spec)
        spec = copy.deepcopy(self.spec)
        spec["devices"]["linux"].update({"route-overrides": {}, "external-controller": "0.0.0.0:9090"})
        with self.assertRaises(ValueError):
            render.render_device("linux", spec)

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
        # Minimal single automatic provider: 1 visible group (`国外流量`), 1 hidden group (`全网优选`),
        # core AI classification + conditional UDP guards preserved targeting `国外流量`, rule-providers kept intact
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
        rules = cfg["rules"]
        for rs in ("openai", "google", "anthropic", "ai-non-cn"):
            main_rule = f"RULE-SET,{rs},国外流量"
            udp_guard = f"AND,((RULE-SET,{rs}),(NETWORK,UDP)),REJECT"
            self.assertIn(main_rule, rules)
            self.assertEqual(rules[rules.index(main_rule) + 1], udp_guard)
        for rp in ("private", "google-cn", "cn-domain", "cn-ip", "openai", "anthropic", "youtube", "google", "ai-non-cn"):
            self.assertIn(rp, cfg["rule-providers"])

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

    def test_google_without_youtube_prevents_google_mrs_swallowing_youtube_in_rules_and_dns(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["services"] = {"google": True}
        cfg = render.render_device("linux", spec)
        rules = cfg["rules"]
        self.assertLess(rules.index("RULE-SET,google-cn,DIRECT"), rules.index("RULE-SET,youtube,国外流量"))
        self.assertLess(rules.index("RULE-SET,youtube,国外流量"), rules.index("RULE-SET,google,Google"))
        self.assertIn("youtube", cfg["rule-providers"])
        self.assertIn("google", cfg["rule-providers"])

        dns_keys = list(cfg["dns"]["nameserver-policy"].keys())
        self.assertLess(dns_keys.index("rule-set:private"), dns_keys.index("rule-set:google-cn"))
        self.assertLess(dns_keys.index("rule-set:google-cn"), dns_keys.index("rule-set:youtube"))
        self.assertLess(dns_keys.index("rule-set:youtube"), dns_keys.index("rule-set:google"))
        cn_bulk_key = next(k for k in dns_keys if k.startswith("rule-set:cn-domain"))
        self.assertLess(dns_keys.index("rule-set:google"), dns_keys.index(cn_bulk_key))
        self.assertEqual(
            cfg["dns"]["nameserver-policy"]["rule-set:youtube"],
            ["https://1.1.1.1/dns-query#国外流量", "https://1.0.0.1/dns-query#国外流量"],
        )

    def test_macos_dns_override_preserved_and_meta_keys_stripped(self) -> None:
        cfg = self.rendered["macos"]
        policy = cfg["dns"]["nameserver-policy"]
        self.assertEqual(policy["rule-set:private"], ["dhcp://en0"])
        self.assertIn("rule-set:openai", policy)
        dns_keys = list(policy.keys())
        cn_bulk_key = next(k for k in dns_keys if k.startswith("rule-set:cn-domain"))
        self.assertLess(dns_keys.index("rule-set:private"), dns_keys.index("rule-set:google-cn"))
        self.assertLess(dns_keys.index("rule-set:google-cn"), dns_keys.index("rule-set:openai"))
        self.assertLess(dns_keys.index("rule-set:openai"), dns_keys.index(cn_bulk_key))
        for name, rendered_cfg in self.rendered.items():
            for meta_key in render.DEVICE_META_KEYS:
                self.assertNotIn(meta_key, rendered_cfg, f"{name}: meta key {meta_key} leaked")

    def test_inline_provider_fixtures_unfiltered_service_group_and_dialer_proxy(self) -> None:
        # 1. Pure-manual single non-region-named node (`My-VPS`) + independent `openai` service
        vps_spec = copy.deepcopy(self.spec)
        vps_spec["providers"] = {
            "my-vps": {
                "type": "inline",
                "health-check": {"enable": False},
                "payload": [
                    {"name": "My-VPS", "type": "http", "server": "example.com", "port": 8080},
                ],
            }
        }
        vps_spec["roles"] = {"automatic": [], "manual": ["my-vps"], "reserve": []}
        vps_spec["regions"] = []
        vps_spec["services"] = {"openai": True}
        vps_cfg = render.render_device("linux", vps_spec)
        self.assertEqual([g for g in vps_cfg["proxy-groups"] if g.get("hidden", False)], [])
        by_name = {g["name"]: g for g in vps_cfg["proxy-groups"]}
        self.assertEqual(by_name["ChatGPT/Codex"]["use"], ["my-vps"])
        self.assertNotIn("filter", by_name["ChatGPT/Codex"])
        self.assertEqual(by_name["ChatGPT/Codex"]["empty-fallback"], "REJECT")
        self.assertEqual(by_name["国外流量"]["empty-fallback"], "REJECT")

        # 2. Native `dialer-proxy` chain on an inline landing node
        chain_spec = copy.deepcopy(self.spec)
        chain_spec["providers"]["landing"] = {
            "type": "inline",
            "health-check": {"enable": False},
            "payload": [
                {
                    "name": "Landing-US",
                    "type": "http",
                    "server": "landing.example.com",
                    "port": 8080,
                    "dialer-proxy": "香港优选",
                }
            ],
        }
        chain_spec["roles"]["manual"] = ["provider-b", "landing"]
        chain_cfg = render.render_device("linux", chain_spec)
        self.assertEqual(
            chain_cfg["proxy-providers"]["landing"]["payload"][0]["dialer-proxy"],
            "香港优选",
        )

    def test_fixed_egress_port_collision_with_native_ports_rejected(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["devices"]["linux"]["mixed-port"] = 7890
        spec["fixed-egress"] = [{"name": "固定出口-冲突", "port": 7890}]
        with self.assertRaises(ValueError):
            render.render_device("linux", spec)

    def test_cross_ruleset_dns_alignment_and_explicit_service_use_isolation(self) -> None:
        # 1. Default merged `ai: true`: google -> 国外流量 must precede ai-non-cn -> AI in DNS policy
        #    so overlapping domains (e.g. gemini.google.com) resolve via the same group as rules.
        ai_cfg = self.rendered["linux"]
        ai_dns = ai_cfg["dns"]["nameserver-policy"]
        ai_keys = list(ai_dns.keys())
        self.assertIn("rule-set:google", ai_dns)
        self.assertEqual(
            ai_dns["rule-set:google"],
            ["https://1.1.1.1/dns-query#国外流量", "https://1.0.0.1/dns-query#国外流量"],
        )
        self.assertLess(ai_keys.index("rule-set:google"), ai_keys.index("rule-set:ai-non-cn"))

        # 2. Explicit `youtube: { target: DIRECT }` emits domestic DNS before `google` unless `dns: false`.
        yt_direct = copy.deepcopy(self.spec)
        yt_direct["services"] = {"google": True, "youtube": {"target": "DIRECT"}}
        yt_cfg = render.render_device("linux", yt_direct)
        yt_dns = yt_cfg["dns"]["nameserver-policy"]
        yt_keys = list(yt_dns.keys())
        self.assertEqual(yt_dns["rule-set:youtube"], yt_dns["rule-set:google-cn"])
        self.assertLess(yt_keys.index("rule-set:youtube"), yt_keys.index("rule-set:google"))

        yt_no_dns = copy.deepcopy(self.spec)
        yt_no_dns["services"] = {"google": True, "youtube": {"target": "DIRECT", "dns": False}}
        self.assertNotIn("rule-set:youtube", render.render_device("linux", yt_no_dns)["dns"]["nameserver-policy"])

        # 3. Explicit `use: [manual]` does NOT silently prepend automatic region groups to `proxies`.
        explicit_use = copy.deepcopy(self.spec)
        explicit_use["services"] = {"openai": {"use": ["manual"]}}
        ex_cfg = render.render_device("linux", explicit_use)
        openai_group = next(g for g in ex_cfg["proxy-groups"] if g["name"] == "ChatGPT/Codex")
        self.assertEqual(openai_group["use"], ["provider-b"])
        self.assertNotIn("proxies", openai_group)

        # 4. Single-airport dual-role (`automatic` + `manual`) exposes both `全网优选` and manual nodes in `国外流量`.
        dual_single = copy.deepcopy(self.spec)
        dual_single["providers"] = {"provider-a": dual_single["providers"]["provider-a"]}
        dual_single["roles"] = {"automatic": ["provider-a"], "manual": ["provider-a"], "reserve": []}
        dual_single["regions"] = []
        dual_single["services"] = {}
        dual_cfg = render.render_device("linux", dual_single)
        main_g = next(g for g in dual_cfg["proxy-groups"] if g["name"] == "国外流量")
        self.assertEqual(main_g["proxies"], ["全网优选", "DIRECT"])
        self.assertEqual(main_g["use"], ["provider-a"])
        # Minimal mode with no divergent targets emits no redundant service DNS entries.
        self.assertNotIn("rule-set:google", dual_cfg["dns"]["nameserver-policy"])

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
            {"name": "固定出口·美国", "port": 20001, "filter": "us"},
            {"name": "固定出口·日本", "port": 20081, "filter": "jp"},
            {"name": "固定出口·德国", "port": 20049, "filter": "de"},
        ]
        spec["devices"]["gateway-home"]["fixed-egress"] = []
        spec["devices"]["gateway-home"]["enable-ads-rule"] = True

        linux_cfg = render.render_device("linux", spec)
        gw_cfg = render.render_device("gateway-home", spec)

        self.assertEqual(
            [g["name"] for g in linux_cfg["proxy-groups"] if not g.get("hidden", False)],
            ["国外流量", "Claude", "Google", "ChatGPT/Codex", "AI普通服务", "固定出口·美国", "固定出口·日本", "固定出口·德国"],
        )
        self.assertEqual(
            [g["name"] for g in gw_cfg["proxy-groups"] if not g.get("hidden", False)],
            ["国外流量", "Claude", "Google", "ChatGPT/Codex", "AI普通服务"],
        )
        self.assertEqual(len([g for g in linux_cfg["proxy-groups"] if g.get("hidden", False)]), 7)

        by_name = {g["name"]: g for g in linux_cfg["proxy-groups"]}
        self.assertEqual(by_name["ChatGPT自动"]["interval"], 300)
        self.assertEqual(by_name["Google自动"]["interval"], 300)
        self.assertEqual(by_name["Claude"]["use"], ["provider-b"])
        self.assertEqual(by_name["Claude"]["empty-fallback"], "REJECT")
        self.assertNotIn("filter", by_name["Claude"])
        self.assertEqual(by_name["固定出口·美国"]["empty-fallback"], "REJECT")
        self.assertEqual(len(linux_cfg["listeners"]), 3)
        self.assertNotIn("listeners", gw_cfg)

        rules = linux_cfg["rules"]
        self.assertLess(rules.index("RULE-SET,google-cn,DIRECT"), rules.index("RULE-SET,youtube,香港优选"))
        self.assertLess(rules.index("RULE-SET,youtube,香港优选"), rules.index("RULE-SET,google,Google"))
        self.assertIn("RULE-SET,tiktok,日本优选", rules)
        gw_rules = gw_cfg["rules"]
        self.assertIn("RULE-SET,ads,REJECT", gw_rules)
        self.assertLess(gw_rules.index("RULE-SET,ads,REJECT"), gw_rules.index("RULE-SET,google-cn,DIRECT"))
        self.assertLess(gw_rules.index("RULE-SET,google-cn,DIRECT"), gw_rules.index("RULE-SET,youtube,香港优选"))
        self.assertLess(gw_rules.index("RULE-SET,youtube,香港优选"), gw_rules.index("RULE-SET,google,Google"))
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
        dns_keys = list(dns_policy.keys())
        cn_bulk_key = next(k for k in dns_keys if k.startswith("rule-set:cn-domain"))
        self.assertLess(dns_keys.index("rule-set:youtube"), dns_keys.index("rule-set:google"))
        self.assertLess(dns_keys.index("rule-set:google"), dns_keys.index(cn_bulk_key))

    def test_top_level_core_and_extra_lists_inherit_append_and_clear(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["core"] = "smart"
        spec["extra-fake-ip-filter"] = ["shared.vpn.example", "+.shared.vpn.example"]
        spec["extra-rules"] = [
            "DOMAIN-SUFFIX,shared.vpn.example,DIRECT",
            "DOMAIN-SUFFIX,dup.example,DIRECT",
        ]
        spec["devices"]["linux"].pop("extra-fake-ip-filter", None)
        spec["devices"]["linux"].pop("extra-rules", None)
        spec["devices"]["windows"]["core"] = "standard"
        spec["devices"]["windows"]["extra-fake-ip-filter"] = ["shared.vpn.example", "win.local.example"]
        spec["devices"]["windows"]["extra-rules"] = [
            "DOMAIN,api.shared.vpn.example,国外流量",
            "DOMAIN-SUFFIX,dup.example,DIRECT",
        ]
        spec["devices"]["macos"]["extra-fake-ip-filter"] = []
        spec["devices"]["macos"]["extra-rules"] = []
        spec["devices"]["gateway-home"]["extra-fake-ip-filter"] = None
        spec["devices"]["gateway-home"]["extra-rules"] = None

        linux_cfg = render.render_device("linux", spec)
        win_cfg = render.render_device("windows", spec)
        mac_cfg = render.render_device("macos", spec)
        gw_cfg = render.render_device("gateway-home", spec)

        # Inherited top-level core & lists on linux
        linux_region = next(g for g in linux_cfg["proxy-groups"] if g["name"] == "全网优选")
        self.assertEqual(linux_region["type"], "smart")
        self.assertIn("shared.vpn.example", linux_cfg["dns"]["fake-ip-filter"])
        self.assertIn("DOMAIN-SUFFIX,shared.vpn.example,DIRECT", linux_cfg["rules"])

        # Overridden core, device-first extra-rules precedence, and deduplication on windows
        win_region = next(g for g in win_cfg["proxy-groups"] if g["name"] == "全网优选")
        self.assertEqual(win_region["type"], "url-test")
        win_fip = win_cfg["dns"]["fake-ip-filter"]
        self.assertEqual(win_fip.count("shared.vpn.example"), 1)
        self.assertIn("win.local.example", win_fip)
        win_rules = win_cfg["rules"]
        self.assertLess(
            win_rules.index("DOMAIN,api.shared.vpn.example,国外流量"),
            win_rules.index("DOMAIN-SUFFIX,shared.vpn.example,DIRECT"),
        )
        self.assertEqual(win_rules.count("DOMAIN-SUFFIX,dup.example,DIRECT"), 1)

        # Explicit [] and null opt-out behave identically
        self.assertNotIn("shared.vpn.example", mac_cfg["dns"]["fake-ip-filter"])
        self.assertNotIn("DOMAIN-SUFFIX,shared.vpn.example,DIRECT", mac_cfg["rules"])
        self.assertNotIn("DOMAIN-SUFFIX,shared.vpn.example,DIRECT", gw_cfg["rules"])

        bad_top_core = copy.deepcopy(spec)
        bad_top_core["core"] = "invalid"
        with self.assertRaises(ValueError):
            render.validate_spec(bad_top_core)

    def test_device_proxy_provider_overrides_merge_and_enforce_probe_boundary(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["devices"]["macos"]["proxy-providers"] = {
            "provider-a": {
                "proxy": "srv-relay",
                "override": {"dialer-proxy": "出口链路"},
            }
        }
        mac_cfg = render.render_device("macos", spec)
        linux_cfg = render.render_device("linux", spec)

        # Device-level provider overrides merge without wiping top-level fields or leaking to other devices
        mac_pa = mac_cfg["proxy-providers"]["provider-a"]
        self.assertEqual(mac_pa["proxy"], "srv-relay")
        self.assertEqual(mac_pa["override"]["dialer-proxy"], "出口链路")
        self.assertEqual(mac_pa["override"]["additional-prefix"], "[ProviderA] ")
        self.assertEqual(mac_pa["url"], spec["providers"]["provider-a"]["url"])
        self.assertNotIn("proxy", linux_cfg["proxy-providers"]["provider-a"])
        self.assertNotIn("dialer-proxy", linux_cfg["proxy-providers"]["provider-a"]["override"])

        # Enabling health-check on a manual/reserve-only provider at device level is still rejected
        bad_spec = copy.deepcopy(self.spec)
        bad_spec["devices"]["macos"]["proxy-providers"] = {
            "provider-b": {"health-check": {"enable": True}}
        }
        with self.assertRaises(ValueError):
            render.validate_spec(bad_spec)

        # Unknown provider names and non-mapping overrides are rejected fail-fast
        for bad_override in (
            {"nonexistent": {"proxy": "srv-relay"}},
            {"provider-a": None},
        ):
            bad_dev = copy.deepcopy(self.spec)
            bad_dev["devices"]["macos"]["proxy-providers"] = bad_override
            with self.assertRaises(ValueError):
                render.validate_spec(bad_dev)

    def test_desktop_default_nameserver_is_direct_domestic_without_fallback(self) -> None:
        for name in ("linux", "windows", "macos"):
            dns = self.rendered[name]["dns"]
            self.assertNotIn("fallback", dns)
            self.assertEqual(dns["nameserver"], dns["direct-nameserver"])
            for server in dns["nameserver"]:
                self.assertTrue(
                    server.endswith("#DIRECT"),
                    f"{name}: default nameserver '{server}' should resolve directly without proxy group dependency",
                )

        # In minimal mode (`services: {}`), services targeting `国外流量` intentionally
        # inherit the direct domestic default nameserver rather than injecting proxied DoH.
        minimal = copy.deepcopy(self.spec)
        minimal["services"] = {}
        min_dns = render.render_device("linux", minimal)["dns"]
        self.assertEqual(min_dns["nameserver"], min_dns["direct-nameserver"])
        for svc_rs in ("rule-set:openai", "rule-set:google", "rule-set:anthropic", "rule-set:ai-non-cn"):
            self.assertNotIn(svc_rs, min_dns["nameserver-policy"])

    def test_gateway_native_profile_and_ads_rule_ordering(self) -> None:
        # Default example `gateway-home` uses `kind: gateway-native` with loopback-only controller
        default_gw = self.rendered["gateway-home"]
        self.assertEqual(default_gw["external-controller"], "127.0.0.1:9090")
        self.assertEqual(default_gw["mixed-port"], 7893)
        for legacy_port in ("port", "socks-port", "redir-port", "tproxy-port"):
            self.assertNotIn(legacy_port, default_gw)
        self.assertNotIn("mtu", default_gw["tun"])

        spec = copy.deepcopy(self.spec)
        spec["devices"]["gateway-home"].update(
            {
                "kind": "gateway-native",
                "enable-ads-rule": True,
                "extra-rules": ["DOMAIN-SUFFIX,allow.ads.local,DIRECT"],
                "dns": {"nameserver-policy": {"+.lan": ["127.0.0.1:5300"]}},
                "external-controller": "0.0.0.0:9090",
                "secret": "test-secret",
                "external-controller-cors": {
                    "allow-origins": ["http://192.168.3.2:9090"],
                    "allow-private-network": True,
                },
            }
        )
        cfg = render.render_device("gateway-home", spec)

        self.assertTrue(cfg["allow-lan"])
        self.assertEqual(cfg["external-controller"], "0.0.0.0:9090")
        self.assertEqual(cfg["secret"], "test-secret")
        self.assertEqual(cfg["tun"]["stack"], "system")
        self.assertEqual(cfg["tun"]["device"], "utun")
        self.assertEqual(cfg["dns"]["listen"], "0.0.0.0:7874")
        self.assertEqual(cfg["dns"]["nameserver-policy"]["+.lan"], ["127.0.0.1:5300"])
        self.assertNotIn("geodata-mode", cfg)
        self.assertNotIn("fallback", cfg["dns"])
        self.assertIs(cfg["lgbm-auto-update"], False)
        region_group = next(g for g in cfg["proxy-groups"] if g["name"] == "全网优选")
        self.assertEqual(region_group["type"], "smart")

        rules = cfg["rules"]
        self.assertLess(rules.index("RULE-SET,private-ip,DIRECT,no-resolve"), rules.index("DOMAIN-SUFFIX,allow.ads.local,DIRECT"))
        self.assertLess(rules.index("DOMAIN-SUFFIX,allow.ads.local,DIRECT"), rules.index("RULE-SET,ads,REJECT"))
        self.assertLess(rules.index("RULE-SET,ads,REJECT"), rules.index("RULE-SET,openai,AI"))
        self.assertLess(rules.index("RULE-SET,openai,AI"), rules.index("RULE-SET,google-cn,DIRECT"))
        self.assertLess(rules.index("RULE-SET,google-cn,DIRECT"), rules.index("RULE-SET,google,国外流量"))
        self.assertLess(rules.index("RULE-SET,google,国外流量"), rules.index("RULE-SET,ai-non-cn,AI"))
        self.assertLess(rules.index("RULE-SET,ai-non-cn,AI"), rules.index("RULE-SET,cn-domain,DIRECT"))
        self.assertEqual(rules[-1], "MATCH,国外流量")

        std_spec = copy.deepcopy(spec)
        std_spec["devices"]["gateway-home"]["core"] = "standard"
        std_cfg = render.render_device("gateway-home", std_spec)
        self.assertNotIn("lgbm-auto-update", std_cfg)
        std_region = next(g for g in std_cfg["proxy-groups"] if g["name"] == "全网优选")
        self.assertEqual(std_region["type"], "url-test")

    def test_lint_spec_reports_hygiene_warnings(self) -> None:
        spec = copy.deepcopy(self.spec)
        spec["devices"]["gateway-home"]["extra-rules"] = ["RULE-SET,ads,REJECT"]
        spec["devices"]["gateway-home"]["external-controller"] = "0.0.0.0:9090"
        spec["devices"]["macos"]["tun"] = {
            "dns-mode": "native",
            "route-exclude-address": ["192.168.3.0/24", "192.168.0.0/16"],
        }
        warnings = render.lint_spec(spec)
        self.assertTrue(
            any("enable-ads-rule: true" in w and "before service rules" in w for w in warnings),
            warnings,
        )
        self.assertTrue(
            any("192.168.3.0/24" in w and "192.168.0.0/16" in w for w in warnings),
            warnings,
        )
        self.assertTrue(
            any("0.0.0.0:9090" in w and "secret" in w for w in warnings),
            warnings,
        )

        # Device-level empty secret overrides top-level secret and must still warn
        override_spec = copy.deepcopy(self.spec)
        override_spec["secret"] = "top-level-secret"
        override_spec["devices"]["gateway-home"]["external-controller"] = "0.0.0.0:9090"
        override_spec["devices"]["gateway-home"]["secret"] = ""
        override_warnings = render.lint_spec(override_spec)
        self.assertTrue(
            any("0.0.0.0:9090" in w and "secret" in w for w in override_warnings),
            override_warnings,
        )


if __name__ == "__main__":
    unittest.main()
