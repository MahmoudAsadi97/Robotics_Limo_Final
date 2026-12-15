#!/usr/bin/env bash
# Stationary checks only. No driver is connected to physical devices.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
stack=${1:?Supply the private course overlay directory}
instruction=${2:-find the black box}
run=$(mktemp -d "$HOME/limo-check-robot.XXXXXXXX")
echo "Local report: $run"
exec > >(tee "$run/console.txt") 2>&1
date -Is
git -C "$here" rev-parse HEAD
echo "1/4 · Local lab configuration"
python3 -B "$here/robot_profile.py" | tee "$run/unit.json"
echo "2/4 · Offline mapping and Nav2 launch inspection"
bash "$here/final_stack.sh" "$stack" inspect >"$run/inspect.txt" 2>&1 || {
    cat "$run/inspect.txt"; exit 1;
}
echo "3/4 · Isolated driver and guard with a virtual serial port"
bash "$here/chassis_check.sh" "$stack" | tee "$run/driver.txt"
echo "4/4 · Live graph query only, domain 93"
rc=0
LIMO_COURSE_DOMAIN=93 bash "$here/final_test.sh" check --instruction "$instruction" > "$run/graph.json" || rc=$?
cat "$run/graph.json"
if [[ $rc == 2 ]] && grep -q '"graph_ready": false' "$run/graph.json"; then
    echo 'Offline checks passed. Live graph unavailable. No motion started.'
elif [[ $rc == 0 ]]; then
    echo 'Graph check passed. Physical stop and command-loss braking still require separate verification.'
else
    echo 'Readiness query failed. Inspect the console log.' >&2
    exit 1
fi
date -Is
exit "$rc"
