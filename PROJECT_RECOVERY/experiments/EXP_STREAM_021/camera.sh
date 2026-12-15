#!/usr/bin/env bash
set -euo pipefail
[[ $# == 2 && ( $1 == fixture || $1 == capture-approved ) && -d $2 && -p /dev/fd/1 && $(id -u) != 0 ]]
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
args=()
if [[ $1 == capture-approved ]]; then
    [[ -c /dev/video0 && ! -L /dev/video0 ]]
    args=(--device=/dev/video0:/dev/video0:rw --group-add "$(stat -c %g /dev/video0)")
fi
exec timeout --signal=KILL 12s docker run --rm --init --pull never --runtime runc --log-driver none \
    --hostname limo-rgb-observer --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --cpus 1 --memory 500m --memory-swap 500m --pids-limit 32 \
    --user "$(id -u):$(id -g)" "${args[@]}" --ulimit core=0 \
    --env HOME=/tmp --tmpfs /tmp:rw,exec,nosuid,nodev,size=16m \
    --mount "type=bind,src=$here/../EXP_RGB_003/capture.py,dst=/original.py,readonly" \
    --mount "type=bind,src=$2,dst=/src,readonly" \
    --mount "type=bind,src=$here/camera_isolated.py,dst=/isolated.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s KILL 8 /usr/bin/python3 -I -B /isolated.py "$1"
