#!/bin/sh
# Run only in the disposable GitHub-hosted Linux runner, never on a Native host.
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] && [ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] || exit 2
home=/etc/mihomo
[ ! -e "$home" ] && [ ! -L "$home" ] || { echo "Refusing existing Native home" >&2; exit 1; }
work=$(mktemp -d)
sudo install -d -m 0700 -o root "$home"
trap 'sudo rm -rf -- "$home"; rm -rf -- "$work"' EXIT
uid=$(id -u)
program=$PWD/deploy/routes/provision-posix.sh
cat > "$work/helper" <<'HELPER'
#!/bin/sh
set -eu
# Only verifies privileged staging, not the production CLI engine.
[ "$1" = routes ] && [ "$(id -u)" = 0 ] && [ "$3" = --native-root ]
case "$2" in
    provision) [ "$5" = --manifest ] && [ "$(stat -c '%u:%a' "$6")" = 0:600 ]; touch "$4/processing/helper-invoked";;
    reconcile) [ "$5" = --offline ];;
    *) exit 1;;
esac
HELPER
chmod 700 "$work/helper"
sha=$(sha256sum "$work/helper" | cut -d' ' -f1)
printf 'mode: rule\n' > "$work/config"
config_sha=$(sha256sum "$work/config" | cut -d' ' -f1)
printf '{"renderedConfigSha256":"%s"}\n' "$config_sha" > "$work/manifest"
sudo install -m 0600 -o root "$work/config" "$home/config.yaml.new"
sudo install -m 0600 -o root "$work/manifest" "$home/config.yaml.new.routes.json"
provision() { sudo "$program" "$uid" "$work/helper" "$1" "$home/config.yaml.new" "$home/config.yaml.new.routes.json"; }
rejected() { if provision "$1"; then echo "Unsafe provisioning accepted" >&2; exit 1; fi; }
# Actual ACL on the protected ancestor rejects before any outside-user staging.
sudo setfacl -m "u:$uid:rwx" "$home"
rejected "$sha"
sudo setfacl -b "$home"
sudo chmod 700 "$home"
# Candidate file must be owned by root and private.
sudo chown "$uid" "$home/config.yaml.new"
rejected "$sha"
sudo chown root "$home/config.yaml.new"
# Existing route directory may not be writable by the requester.
sudo install -d -m 0700 -o root "$home/route-overrides"
sudo setfacl -m "u:$uid:rwx" "$home/route-overrides"
rejected "$sha"
sudo setfacl -b "$home/route-overrides"
sudo chmod 700 "$home/route-overrides"
# Copying a mismatched binary must fail before root executes it; stage retired.
rejected 0000000000000000000000000000000000000000000000000000000000000000
! sudo test -e "$home/route-overrides/processing/helper-invoked"
[ -z "$(sudo find "$home/route-overrides/processing" -maxdepth 1 -name 'provision.*' -print)" ]
# Correct reviewed synthetic executable is run under a private stage; access
# grants are exactly as intended, and a same-owner reprovision also works.
provision "$sha"
sudo test -f "$home/route-overrides/processing/helper-invoked"
[ ! -w "$home/route-overrides" ] && [ -w "$home/route-overrides/requests" ]
[ -r "$home/route-overrides/receipts" ] && [ ! -w "$home/route-overrides/receipts" ]
[ ! -r "$home/route-overrides/slots" ] && [ ! -r "$home/route-overrides/processing" ]
provision "$sha"
[ ! -e "$home/.route-provision.lock" ]
[ -z "$(sudo find "$home/route-overrides/processing" -maxdepth 1 -name 'provision.*' -print)" ]
echo 'native POSIX provisioning: unsafe ACL/owner, digest mismatch, private stage, owner grants and reprovision passed'
