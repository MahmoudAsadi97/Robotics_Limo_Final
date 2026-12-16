#!/usr/bin/env bash
# The Orin Nano has 7.5 GB shared by CPU and GPU, and the lab stack uses a large part of it. On
# 16 December 2026 the computer rebooted while the simulator, the policy server and an image build by
# someone else ran together with RAM and swap full. This guard watches the available memory and
# kills ONLY the policy server and the containers on the simulation's network when it runs low.
#
#   bash simulation/mem_guard.sh check     # exit 1 unless there is room to start the simulation
#   bash simulation/mem_guard.sh watch     # runs until the simulation stops (run_sim.sh starts it)
set -u
available() { awk '/^MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
swapfree() { awk '/^SwapFree/ {print int($2/1024)}' /proc/meminfo; }
# Danger is little RAM AND little swap left to move things to (at the reboot: 0.1 GB and none), or
# hardly any RAM at all. A short dip with gigabytes of swap free is normal and not a reason to stop.
low() {
    local ram swap; ram=$(available) swap=$(swapfree)
    [ "$ram" -lt 150 ] || { [ "$ram" -lt 500 ] && [ "$swap" -lt 1200 ]; } || [ "$swap" -lt 500 ]
}
case "${1:-}" in
  check)
    need=${MEM_START_MB:-2800}
    if [ "$(available)" -lt "$need" ] || [ "$(swapfree)" -lt 1500 ]; then
        echo "not starting: $(available) MB RAM available (need $need) and $(swapfree) MB swap free (need 1500)" >&2; exit 1
    fi ;;
  watch)
    strikes=0
    while docker inspect limo_sim >/dev/null 2>&1; do
        if low; then strikes=$((strikes + 1)); else strikes=0; fi
        if [ $strikes -ge 3 ]; then
            echo "$(date '+%F %T') low memory: $(available) MB RAM, $(swapfree) MB swap. Stopping simulation and policy server"
            { docker ps --format '{{.Names}}' | grep -E '^vla-policy-[0-9]+$'
              docker ps --filter network=limo_sim_ros --format '{{.Names}}'; } | xargs -r docker kill
            exit 1
        fi
        sleep 1
    done ;;
  *) echo "usage: mem_guard.sh check|watch" >&2; exit 2 ;;
esac
