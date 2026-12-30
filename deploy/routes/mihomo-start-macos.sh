#!/bin/sh
set -eu
home='/Library/Application Support/mihomo'
"$home/zashboard-routes" routes reconcile --native-root "$home/route-overrides" --offline
exec /usr/local/bin/mihomo -d "$home"
