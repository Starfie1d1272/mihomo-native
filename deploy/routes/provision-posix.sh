#!/bin/sh
# One-time administrator provisioning for an already staged candidate config.
# Run while the Native service and route scheduler are stopped.
set -eu
umask 077
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
if [ "$#" -lt 5 ] || [ "$#" -gt 6 ]; then
    echo "Usage: sudo $0 OWNER_UID ZASHBOARD_BINARY BINARY_SHA256 CANDIDATE_CONFIG MANIFEST [PRIVATE_TOKEN_FILE]" >&2
    exit 2
fi
[ "$(id -u)" = 0 ] || { echo "Administrator provisioning required" >&2; exit 1; }
owner=$1; binary=$2; binary_hash=$3; config=$4; manifest=$5; token=${6:-}
case "$owner" in ''|*[!0-9]*|0) echo "Use a non-root local owner UID" >&2; exit 2;; esac
account=$(id -nu "$owner")
case "$(uname -s)" in
    Linux) home=/etc/mihomo; command -v setfacl >/dev/null; command -v getfacl >/dev/null; command -v systemctl >/dev/null;;
    Darwin) home='/Library/Application Support/mihomo';;
    *) echo "Unsupported Native service platform" >&2; exit 1;;
esac
root="$home/route-overrides"
helper="$home/zashboard-routes"
[ "$config" = "$home/config.yaml.new" ] && [ "$manifest" = "$home/config.yaml.new.routes.json" ] || {
    echo "Stage both candidate and sidecar in protected Native HomeDir first" >&2; exit 1;
}
# Verify the protected hierarchy before creating/changing anything. Ordinary ACL
# write grants on ancestors are never accepted. Existing dedicated ACLs may only
# name the bound owner with the same read/inbox access that this script installs.
python3 -I - "$home" "$owner" "$account" "$config" "$manifest" "$helper" "$token" "$binary" "$binary_hash" <<'PYSAFE'
import os, pathlib, re, stat, subprocess, sys
home, owner, account, config, manifest, helper, token, binary, digest = sys.argv[1:]
linux = sys.platform.startswith("linux")
write_rights = {"write", "append", "delete", "writeattr", "writeextattr", "writesecurity", "chown", "add_file", "add_subdirectory", "delete_child", "write_data", "append_data", "write_owner", "write_attributes"}
read_rights = {"read", "list", "search", "execute", "readattr", "readextattr", "readsecurity", "read_data"}

def unsafe(p):
    raise SystemExit("Unsafe administrator path or ACL: " + str(p))

def inspect(p, directory, role="ancestor", optional=False):
    p = pathlib.Path(p)
    try:
        st = p.lstat()
    except FileNotFoundError:
        if optional:
            return
        raise
    if st.st_uid != 0 or not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)):
        unsafe(p)
    if not directory and st.st_nlink != 1:
        unsafe(p)
    if role == "ancestor":
        if st.st_mode & 0o022:
            unsafe(p)
    elif role == "private":
        if st.st_mode & 0o077:
            unsafe(p)
    elif st.st_mode & (0o007 if linux else 0o027):
        unsafe(p)
    if linux:
        acl = subprocess.check_output(["getfacl", "-ncp", "-e", str(p)], text=True)
        for line in acl.splitlines():
            if not line or line.startswith("#"):
                continue
            default = line.startswith("default:")
            raw, _, effective = line.removeprefix("default:").partition("#effective:")
            fields = raw.strip().split(":")
            if len(fields) != 3:
                unsafe(p)
            kind, who, perms = fields
            perms = effective.strip() if effective else perms
            if kind == "mask" or kind == "user" and who in ("", "0"):
                continue
            if role == "ancestor":
                if "w" in perms:
                    unsafe(p)
            elif kind == "user" and who == owner and role in ("read", "inbox"):
                allowed = "r--" if default else ("rwx" if role == "inbox" else "r-x")
                if set(perms) - set(allowed + "-"):
                    unsafe(p)
                if default and role == "inbox" and set(perms) - {"-"}:
                    unsafe(p)
            elif set(perms) - {"-"}:
                unsafe(p)
    else:
        acl = subprocess.check_output(["ls", "-lde", str(p)], text=True)
        for line in acl.splitlines()[1:]:
            match = re.fullmatch(r"\s*\d+:\s+(user|group):(.+?)\s+(?:inherited\s+)?(allow|deny)\s+(.+)", line)
            if not match:
                unsafe(p)
            kind, who, action, permissions = match.groups()
            rights = set(permissions.split(",")) - {"file_inherit", "directory_inherit", "limit_inherit", "only_inherit", "inherited"}
            if action == "deny" or kind == "user" and who in ("root", "0"):
                continue
            if role == "ancestor":
                if rights & write_rights or rights - read_rights:
                    unsafe(p)
            elif kind == "user" and who == account and role in ("read", "inbox"):
                allowed = read_rights | ({"add_file", "delete_child"} if role == "inbox" else set())
                if rights - allowed:
                    unsafe(p)
            elif rights:
                unsafe(p)

p = pathlib.Path(home)
for ancestor in reversed([p, *p.parents]):
    inspect(ancestor, True)
for source in (config, manifest):
    inspect(source, False, "private")
inspect(helper, False, "private", optional=True)
route = p / "route-overrides"
inspect(route, True, "read", optional=True)
for name, role in (("slots", "private"), ("processing", "private"), ("receipts", "read"), ("requests", "inbox")):
    inspect(route / name, True, role, optional=True)
if token:
    t = pathlib.Path(token)
    if not t.is_absolute():
        unsafe(t)
    for ancestor in reversed(t.parents):
        inspect(ancestor, True)
    inspect(t, False, "private")
b = pathlib.Path(binary)
if not b.is_absolute() or not stat.S_ISREG(b.lstat().st_mode) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
    raise SystemExit("Supply an absolute reviewed binary path and its verified SHA256")
PYSAFE
# Do not race the old scheduler or another administrator provisioning operation.
case "$(uname -s)" in
    Linux)
        for unit in mihomo.service mihomo-route-overrides.service mihomo-route-overrides.path mihomo-route-overrides.timer; do
            state=$(systemctl is-active "$unit" || true)
            case "$state" in inactive|failed|unknown) :;; *) echo "Stop $unit before explicit provisioning" >&2; exit 1;; esac
        done;;
    Darwin)
        for label in com.mihomo.daemon com.mihomo.route-overrides; do
            if launchctl print "system/$label" >/dev/null 2>&1; then echo "Boot out $label before explicit provisioning" >&2; exit 1; fi
        done;;
esac
lock="$home/.route-provision.lock"
mkdir -m 0700 "$lock" || { echo "Another provisioning operation or stale lock requires review" >&2; exit 1; }
stage=
cleanup() {
    if [ -n "$stage" ]; then
        rm -f "$stage/helper.new" "$stage/manifest.input" "$stage/controller-token.input"
        rmdir "$stage"
    fi
    rmdir "$lock"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
# Preserve lease data; only install the dedicated access boundary.
for d in "$root" "$root/slots" "$root/processing" "$root/receipts" "$root/requests"; do
    if [ ! -d "$d" ]; then install -d -m 0700 -o root "$d"; fi
done
case "$(uname -s)" in
    Linux)
        # Do not narrow a previously authorized HomeDir traversal ACL.
        if ! sudo -u "#$owner" test -x "$home"; then setfacl -m "u:$owner:--x" "$home"; fi
        for d in "$root" "$root/slots" "$root/processing" "$root/receipts" "$root/requests"; do
            setfacl -b -k "$d"; chmod 700 "$d"
        done
        setfacl -m "u:$owner:r-x,d:u:$owner:r--" "$root" "$root/receipts"
        setfacl -m "u:$owner:rwx" "$root/requests"
        ;;
    Darwin)
        if ! sudo -u "#$owner" test -x "$home"; then chmod +a "$account allow search" "$home"; fi
        for d in "$root" "$root/slots" "$root/processing" "$root/receipts" "$root/requests"; do
            chmod -N "$d"; chmod 700 "$d"
        done
        chmod +a "$account allow list,search,readattr,readextattr,readsecurity,file_inherit" "$root" "$root/receipts"
        chmod +a "$account allow list,search,add_file,delete_child,readattr,readextattr,readsecurity" "$root/requests"
        ;;
esac
# Fresh administrator-only staging; no fixed path from an old operation is reused.
stage=$(mktemp -d "$root/processing/provision.XXXXXXXX")
install -m 0600 -o root "$manifest" "$stage/manifest.input"
install -m 0700 -o root "$binary" "$stage/helper.new"
python3 -I - "$config" "$stage/manifest.input" "$stage/helper.new" "$binary_hash" <<'PY'
import hashlib, json, pathlib, sys
config, manifest, binary = map(pathlib.Path, sys.argv[1:4])
if hashlib.sha256(config.read_bytes()).hexdigest() != json.loads(manifest.read_text())["renderedConfigSha256"]:
    raise SystemExit("Candidate config and route manifest do not match")
if hashlib.sha256(binary.read_bytes()).hexdigest() != sys.argv[4].lower():
    raise SystemExit("Copied helper does not match the reviewed binary SHA256")
PY
if [ -n "$token" ]; then
    install -m 0600 -o root "$token" "$stage/controller-token.input"
    "$stage/helper.new" routes provision --native-root "$root" --manifest "$stage/manifest.input" --owner "$owner" --controller-token-file "$stage/controller-token.input"
    rm -f "$stage/controller-token.input"
else
    "$stage/helper.new" routes provision --native-root "$root" --manifest "$stage/manifest.input" --owner "$owner"
fi
"$stage/helper.new" routes reconcile --native-root "$root" --offline
mv -f "$stage/helper.new" "$helper"
cleanup
trap - EXIT HUP INT TERM
echo "Route state provisioned; install platform lifecycle hooks before starting Native."
