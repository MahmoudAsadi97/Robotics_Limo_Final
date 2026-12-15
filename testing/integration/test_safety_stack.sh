#!/usr/bin/env bash
# Real ROS processes on an isolated network with a virtual sensor and chassis.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
folder=$(mktemp -d "$HOME/limo-safety-test.XXXXXXXX")
log="$folder/ros.log"
echo "Isolated safety test · No physical motor access · Log $log"
if ! bash "$here/chassis_check.sh" "${1:?Supply the prepared stack directory}" safety >"$log" 2>&1 ||
   ! grep -q '"collision_stop": true' "$log" ||
   ! grep -q 'collision_monitor-.*process has finished cleanly' "$log"; then
    tail -30 "$log" >&2
    exit 1
fi
grep -E '^Collision monitor ACTIVE|^Watchdog zero|^\{"guard_limit' "$log"
echo 'Software checks passed. Physical stopping remains unverified.'
