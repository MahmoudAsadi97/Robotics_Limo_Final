#!/usr/bin/env bash
# Keep a study going to the end: restart the simulation if the memory guard stopped it, then resume.
# Finished trials are kept; a trial that was interrupted was never recorded and runs again.
#   bash simulation/supervise.sh ~/sim-work/study-01 run        (or: control)
set -u
here=$(cd "$(dirname "$0")" && pwd -P)
for attempt in $(seq 1 15); do
    if ! docker inspect limo_sim >/dev/null 2>&1; then
        bash "$here/run_sim.sh" down
        until bash "$here/mem_guard.sh" check; do sleep 30; done
        bash "$here/run_sim.sh" up && sleep 35
    fi
    echo "$(date '+%F %T') $2 attempt $attempt"
    python3 -u "$here/run_trials.py" "$2" --study "$1" && { echo "$(date '+%F %T') $2 COMPLETE"; exit 0; }
    sleep 10
done
echo "$2 NOT COMPLETE"; exit 1
