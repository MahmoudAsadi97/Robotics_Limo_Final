#!/usr/bin/env bash
# The fixture is the default. The physical experiment lead owns the single approved invocation.
set -euo pipefail
mode=${1:-fixture}
if [[ $# -gt 1 || ( "$mode" != fixture && "$mode" != capture-approved ) ]]; then
    echo 'Usage: run.sh fixture | capture-approved' >&2
    exit 2
fi
if [[ $(id -u) == 0 ]]; then
    echo 'Run as the nonroot operator.' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
device_args=()
if [[ "$mode" == capture-approved ]]; then
    # Metadata only. The driver opens the serial endpoint after the inner guard passes.
    tty=$(python3 -B "$here/isolation.py" resolve)
    device_args=(--device="$tty:/dev/ydlidar:rw" --group-add "$(stat -Lc %g "$tty")"
                 --env "SCAN_SOURCE_TTY=${tty##*/}" --env "SCAN_SOURCE_DEV=$(stat -Lc %t:%T "$tty")")
fi
exec timeout --signal=KILL 36s docker run --rm --init --pull never --runtime runc \
    --hostname limo-scan-observer --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --cpus 2 --memory 700m --pids-limit 128 --ulimit core=0 \
    --user "$(id -u):$(id -g)" "${device_args[@]}" \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m --env HOME=/tmp --env ROS_DOMAIN_ID=94 \
    --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env ROS_LOG_DIR=/tmp/roslog --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$here/isolation.py,dst=/isolation.py,readonly" \
    --mount "type=bind,src=$here/observe.py,dst=/observe.py,readonly" \
    --mount "type=bind,src=$here/../../scripts/sensor_health.py,dst=/sensor_health.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s TERM -k 2 28 /bin/bash -c \
    'source /opt/ros/jazzy/setup.bash && source /opt/limo_ws/install/local_setup.bash && exec python3 -B /isolation.py "$1"' \
    isolation "$mode"
