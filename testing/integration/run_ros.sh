#!/usr/bin/env bash
# Device-free SLAM and planner rehearsal. Prints a JSON report to stdout.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../.." && pwd -P)
report=$(realpath -e "${1:-$root/PROJECT_RECOVERY/experiments/EXP_INTEGRATION_025/visible.json}")
entry=ros_rehearsal.py
case ${2:-default} in
    default) ;;
    box) entry=box_mission.py ;;
    patrol) entry=archive_patrol.py ;;
    *) echo "Unknown rehearsal mode: $2" >&2; exit 2 ;;
esac
image=sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa
exec docker run --init --rm --pull never --runtime runc --network none --ipc private \
    --read-only --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --cpus 2 --memory 1g --pids-limit 160 --ulimit core=0 \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=96m --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog \
    --env ROS_DOMAIN_ID=97 --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$here,dst=/testing/integration,readonly" \
    --mount "type=bind,src=$root/testing/replay,dst=/testing/replay,readonly" \
    --mount "type=bind,src=$root/PROJECT_RECOVERY/config/safety.example.json,dst=/limits.json,readonly" \
    --mount "type=bind,src=$report,dst=/target.json,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s TERM -k 2 80 /bin/bash -c \
    'source /opt/ros/jazzy/setup.bash && exec python3 "/testing/integration/$1"' fixture "$entry"
