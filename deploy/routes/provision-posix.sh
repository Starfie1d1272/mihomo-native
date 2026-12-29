#!/bin/sh
# One-time administrator provisioning for an already staged candidate config.
# Run while the Native service is stopped; routine CLI requests need no elevation.
set -eu
if [ "$#" -lt 4 ] || [ "$#" -gt 5 ]; then
    echo "Usage: sudo $0 OWNER_UID ZASHBOARD_BINARY CANDIDATE_CONFIG MANIFEST [PRIVATE_TOKEN_FILE]" >&2
    exit 2
fi
[ "$(id -u)" = 0 ] || { echo "Administrator provisioning required" >&2; exit 1; }
owner=$1; binary=$2; config=$3; manifest=$4; token=${5:-}
case "$owner" in ''|*[!0-9]*|0) echo "Use a non-root local owner UID" >&2; exit 2;; esac
case "$(uname -s)" in
    Linux) home=/etc/mihomo; command -v setfacl >/dev/null; command -v systemctl >/dev/null;;
    Darwin) home='/Library/Application Support/mihomo';;
    *) echo "Unsupported Native service platform" >&2; exit 1;;
esac
root="$home/route-overrides"
helper="$home/zashboard-routes"
# The existing Native HomeDir must be administrator-owned, not a link.
[ -d "$home" ] && [ ! -L "$home" ] || exit 1
case "$(uname -s)" in
    Linux) [ "$(stat -c %u "$home")" = 0 ] || exit 1;;
    Darwin) [ "$(stat -f %u "$home")" = 0 ] || exit 1;;
esac
# Reject any ordinary write permission on the native HomeDir and dedicated tree.
# Named writable ACLs on the request inbox are intentional; other directories must
# be trusted before the administrator invokes the staged binary.
python3 -I - "$home" <<'PYSAFE'
import os, stat, sys
p = sys.argv[1]
while True:
    st = os.lstat(p)
    if st.st_uid != 0 or not stat.S_ISDIR(st.st_mode) or st.st_mode & 0o022:
        raise SystemExit("Unsafe administrator directory: " + p)
    parent = os.path.dirname(p)
    if parent == p:
        break
    p = parent
PYSAFE
# Reject a running service; pre-start reconciliation is mandatory.
case "$(uname -s)" in
    Linux) if systemctl is-active --quiet mihomo.service; then echo "Stop mihomo.service during explicit provisioning" >&2; exit 1; fi;;
    Darwin) if launchctl print system/com.mihomo.daemon >/dev/null 2>&1; then echo "Boot out com.mihomo.daemon during explicit provisioning" >&2; exit 1; fi;;
esac
# The normal Native deployment flow stages config.new in protected HomeDir.
[ "$config" = "$home/config.yaml.new" ] && [ -f "$config" ] && [ ! -L "$config" ] || {
    echo "Stage candidate as protected $home/config.yaml.new first" >&2; exit 1;
}
# Existing lease data is not reset. A legacy or incompatible tree must be reviewed.
[ ! -L "$root" ] || exit 1
if [ ! -d "$root" ]; then install -d -m 0700 -o root "$root"; fi
for d in slots processing receipts requests; do
    [ ! -L "$root/$d" ] || exit 1
    if [ ! -d "$root/$d" ]; then install -d -m 0700 -o root "$root/$d"; fi
done
python3 -I - "$root" <<'PYSAFE'
import os, pathlib, stat, sys
root = pathlib.Path(sys.argv[1])
for p in [root, *(root / x for x in ("slots", "processing", "receipts", "requests"))]:
    st = p.lstat()
    if st.st_uid != 0 or not stat.S_ISDIR(st.st_mode) or st.st_mode & 0o002:
        raise SystemExit("Unsafe route directory: " + str(p))
PYSAFE
# ACLs on these dedicated directories only; never grant access to config or token.
case "$(uname -s)" in
    Linux)
        setfacl -m "u:$owner:--x" "$home"
        setfacl -m "u:$owner:r-x,d:u:$owner:r--" "$root"
        setfacl -b -k "$root/slots" "$root/processing"
        chmod 700 "$root/slots" "$root/processing"
        setfacl -m "u:$owner:r-x,d:u:$owner:r--" "$root/receipts"
        setfacl -m "u:$owner:rwx" "$root/requests"
        ;;
    Darwin)
        account=$(id -nu "$owner")
        # file_inherit only: named owner receives read permission for atomic state/receipt files.
        chmod +a "$account allow search" "$home"
        chmod +a "$account allow list,search,readattr,readextattr,readsecurity,file_inherit" "$root" "$root/receipts"
        chmod +a "$account allow list,search,add_file,delete_child,readattr,readextattr,readsecurity" "$root/requests"
        chmod -N "$root/slots" "$root/processing"
        chmod 700 "$root/slots" "$root/processing"
        ;;
esac
# Copy the operator-selected reviewed binary and sidecar into protected staging.
# Do not invoke the caller's executable directly with elevated privileges.
install -m 0600 -o root "$manifest" "$root/processing/manifest.input"
python3 -I - "$config" "$root/processing/manifest.input" <<'PY'
import hashlib, json, pathlib, sys
config, manifest = map(pathlib.Path, sys.argv[1:])
if hashlib.sha256(config.read_bytes()).hexdigest() != json.loads(manifest.read_text())["renderedConfigSha256"]:
    raise SystemExit("Candidate config and route manifest do not match")
PY
install -m 0700 -o root "$binary" "$root/processing/helper.new"
stage="$root/processing/helper.new"
trap 'rm -f "$root/processing/helper.new" "$root/processing/manifest.input" "$root/processing/controller-token.input"' EXIT HUP INT TERM
if [ -n "$token" ]; then
    install -m 0600 -o root "$token" "$root/processing/controller-token.input"
    "$stage" routes provision --native-root "$root" --manifest "$root/processing/manifest.input" --owner "$owner" --controller-token-file "$root/processing/controller-token.input"
    rm -f "$root/processing/controller-token.input"
else
    "$stage" routes provision --native-root "$root" --manifest "$root/processing/manifest.input" --owner "$owner"
fi
"$stage" routes reconcile --native-root "$root" --offline
mv -f "$stage" "$helper"
echo "Route state provisioned; install platform lifecycle hooks before starting Native."
