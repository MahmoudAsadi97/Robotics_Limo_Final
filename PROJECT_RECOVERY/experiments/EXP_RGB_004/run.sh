#!/usr/bin/env bash
set -euo pipefail

mode=${1:-check}
if [[ $# -gt 1 || ( "$mode" != check && "$mode" != capture-approved ) ]]; then
    echo "Usage: run.sh check | capture-approved" >&2
    exit 2
fi
if [[ $(id -u) == 0 ]]; then
    echo "Run as the nonroot project operator." >&2
    exit 2
fi

here=$(cd -- "$(dirname -- "$0")" && pwd -P)
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
device_args=()
if [[ "$mode" == capture-approved ]]; then
    # The supervisor and experiment lead verify the physical preconditions separately.
    [[ -c /dev/video0 && ! -L /dev/video0 ]]
    device_args=(--device=/dev/video0:/dev/video0:rw --group-add "$(stat -c %g /dev/video0)")
fi
exec timeout --signal=KILL 12s docker run --rm --init --pull never --runtime runc \
    --hostname limo-rgb-observer --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --cpus 1 --memory 500m --pids-limit 32 \
    --user "$(id -u):$(id -g)" "${device_args[@]}" --ulimit core=0 \
    --env OPENBLAS_NUM_THREADS=1 --env OMP_NUM_THREADS=1 --env HOME=/tmp \
    --tmpfs /tmp:rw,exec,nosuid,nodev,size=16m \
    --mount "type=bind,src=$here/../EXP_RGB_003/capture.py,dst=/original.py,readonly" \
    --mount "type=bind,src=$here/native.c,dst=/native.c,readonly" \
    --mount "type=bind,src=$here/capture.py,dst=/capture.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s KILL 8 /usr/bin/python3 -I -B /capture.py "$mode"
