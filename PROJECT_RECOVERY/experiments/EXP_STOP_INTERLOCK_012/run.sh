#!/usr/bin/env bash
# Replay with a second ROS node enforcing scan freshness and validity downstream of Nav2.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
team_repo=${1:-/home/student/limo_nav}
cfg=$(mktemp)
trap 'rm -f -- "$cfg"' EXIT
git -C "$team_repo" show 31eccddbd87135e599020cf522773e7e8b20f2d9:source/limo_safety/config/collision_monitor.yaml > "$cfg"
scan="$here/../EXP_SCAN_009/live-20261211T113520Z-2yzahwos/result.json"
image=sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa
timeout --signal=KILL 65s docker run --init --rm --pull never --runtime runc \
    --network none --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" --pids-limit 96 --cpus 3 --memory 650m --ulimit core=0 \
    --hostname limo-dds-replay --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m \
    --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env ROS_DOMAIN_ID=96 \
    --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$here/../EXP_STOP_DDS_011/replay.py,dst=/original.py,readonly" \
    --mount "type=bind,src=$here/../../../code/edge_deploy/scan_interlock.py,dst=/scan_interlock.py,readonly" \
    --mount "type=bind,src=$here/interlock_node.py,dst=/interlock_node.py,readonly" \
    --mount "type=bind,src=$here/replay.py,dst=/replay.py,readonly" \
    --mount "type=bind,src=$cfg,dst=/team.yaml,readonly" \
    --mount "type=bind,src=$scan,dst=/scans.json,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s TERM -k 2 58 /bin/bash -c \
    'source /opt/ros/jazzy/setup.bash && source /opt/limo_ws/install/local_setup.bash && exec python3 -B /replay.py'
