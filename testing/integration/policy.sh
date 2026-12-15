#!/usr/bin/env bash
# One already-decoded RGB8 image on stdin; one prediction report on stdout.
set -euo pipefail
: "${ARTIFACTS:?set to pinned model assets directory}" "${TEXT_SOURCE:?set to the verified compact text artifact}"
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../.." && pwd -P)
image=sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305
group=$(stat -c '%g' /dev/nvmap)
exec timeout --signal=KILL 75s docker run --rm --init -i --pull never --runtime nvidia \
    --hostname lelan-report-only --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --pids-limit 128 --cpus=2 --memory 3900m --ulimit core=0 \
    --user "$(id -u):$(id -g)" --group-add "$group" --tmpfs /tmp:rw,noexec,nosuid,nodev,size=100m \
    --env CUDA_CACHE_DISABLE=1 --env PYTHONDONTWRITEBYTECODE=1 --env HOME=/tmp \
    --env PYTHONPATH=/bench:/clip:/deps --env OPENBLAS_NUM_THREADS=1 \
    --mount "type=bind,src=$(realpath -e "$ARTIFACTS/clip"),dst=/clip,readonly" \
    --mount "type=bind,src=$(realpath -e "$ARTIFACTS/deps"),dst=/deps,readonly" \
    --mount "type=bind,src=$(realpath -e "$ARTIFACTS/exports/try2/lelan.fp16.plan"),dst=/engine.plan,readonly" \
    --mount "type=bind,src=$(realpath -e "$TEXT_SOURCE"),dst=/text.pth,readonly" \
    --mount "type=bind,src=$root/code/edge_benchmark,dst=/bench,readonly" \
    --mount "type=bind,src=$root/PROJECT_RECOVERY/experiments/EXP_VLA_006/compute.py,dst=/compute.py,readonly" \
    --mount "type=bind,src=$here/prompt_policy.py,dst=/prompt_policy.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s KILL 60 /usr/bin/python3 -B /prompt_policy.py "$1"
