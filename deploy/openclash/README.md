# OpenClash Gateway Deployment

Gateways retain OpenClash to handle Dnsmasq integration, OpenWrt firewall rules, and LAN MAC/IP bypass while sharing the same `base.yaml` business policy.

## Pre-Deployment Checks

1. Verify the installed Smart core on the router supports `.mrs` rule-providers, `path-in-bundle`, and `rule-set:` references in `dns.nameserver-policy` using `clash_meta -t -f <rendered>.yaml`.
2. Keep required ASN/MMDB databases intact if `prefer-asn: true` is enabled on Smart groups.
3. Verify the Smart `policy-priority` direction on your installed core via the controller weights endpoint (`GET /group/<name>/weights`).
4. Confirm only 5 visible proxy groups appear in Zashboard and manual/reserve providers emit zero background health-check requests.
