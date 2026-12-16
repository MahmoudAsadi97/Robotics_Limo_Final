#!/usr/bin/env bash
# The motion acceptance ladder of docs/FINAL_RUNBOOK.md, on the simulated robot.
#   REPORTS=~/sim-work/ladder bash simulation/run_ladder.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source simulation/sim_env.sh
: "${REPORTS:?directory for the JSON reports}"
mkdir -p "$REPORTS"
layout() { OUT=$REPORTS bash code/run_in_stack.sh simulation/sim_tools.py layout "$1" < /dev/null > /dev/null; }
failed=0
for test in idle forward command-loss turn-left turn-right lidar-block lidar-approach; do
    x=3.0                                          # cabinet origin; its front face is 0.336 m nearer
    [ $test = lidar-block ] && x=0.641             # 0.20 m from the LiDAR
    [ $test = lidar-approach ] && x=1.19           # 0.75 m from the LiDAR
    layout "{\"id\": \"ladder-$test\", \"robot\": [0, 0, 0], \"objects\": {\"nightstand\": [$x, 0, 0]}}"
    # the typed confirmation is the simulated host's name; on the robot an operator types the real one
    log=$(printf 'limo-sim\n\n' | OUT=$REPORTS bash code/run_in_stack.sh code/motion_check/motion_check.py \
        $test --sim-time --out /out 2>&1) || true
    echo "$log" | grep -E "^$test: |NOT STARTED|Traceback" || { echo "$test: NO RESULT"; echo "$log" | tail -5; }
    echo "$log" | grep -q "^$test: PASS" || failed=1
done
exit $failed
