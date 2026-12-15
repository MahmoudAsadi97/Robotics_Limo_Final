#!/usr/bin/env bash
# Bounded scanner half of the 014 stationary shadow capture.
set -euo pipefail
mode=${1:-fixture}
if ! { [[ "$mode" == fixture && $# -le 1 ]] || [[ "$mode" == capture-approved && $# -eq 2 ]]; }; then
    echo 'Usage: scan.sh fixture | capture-approved <approved-attempt-directory>' >&2
    exit 2
fi
if [[ $(id -u) == 0 ]]; then
    echo 'Run as the nonroot operator.' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
previous="$here/../EXP_SCAN_007"
image=sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa
device_args=()
if [[ "$mode" == capture-approved ]]; then
    python3 -B "$here/scan_claim.py" "$2" >&2
    tty=$(python3 -B "$previous/isolation.py" resolve)
    device_args=(--device="$tty:/dev/ydlidar:rw" --group-add "$(stat -Lc %g "$tty")"
                 --env "SCAN_SOURCE_TTY=${tty##*/}" --env "SCAN_SOURCE_DEV=$(stat -Lc %t:%T "$tty")")
fi
exec timeout --signal=KILL 36s docker run --rm --init --pull never --runtime runc \
    --hostname limo-scan-observer --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --cpus 2 --memory 700m --pids-limit 128 --ulimit core=0 \
    --user "$(id -u):$(id -g)" "${device_args[@]}" \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m --env HOME=/tmp --env ROS_DOMAIN_ID=94 \
    --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env ROS_LOG_DIR=/tmp/roslog --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$previous/isolation.py,dst=/isolation.py,readonly" \
    --mount "type=bind,src=$previous/observe.py,dst=/scan_observer_007.py,readonly" \
    --mount "type=bind,src=$here/../EXP_SCAN_008/observe.py,dst=/scan_observer_008.py,readonly" \
    --mount "type=bind,src=$here/../EXP_SCAN_009/observe.py,dst=/scan_observer_009.py,readonly" \
    --mount "type=bind,src=$here/scan.py,dst=/observe.py,readonly" \
    --mount "type=bind,src=$here/../../scripts/sensor_health.py,dst=/sensor_health.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s TERM -k 2 28 /bin/bash -c \
    'source /opt/ros/jazzy/setup.bash && source /opt/limo_ws/install/local_setup.bash && exec python3 -B /isolation.py "$1"' \
    isolation "$mode"
