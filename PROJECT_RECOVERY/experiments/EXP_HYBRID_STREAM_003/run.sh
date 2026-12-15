#!/usr/bin/env bash
# Restored fixed artifacts from the prior LeLaN study. Runs no ROS processes.
set -euo pipefail
: "${ARTIFACTS:?pinned local sources, public inputs and exports/try2/lelan.fp16.plan required}"
: "${TEXT_SOURCE:?path to validated compact eager CLIP text artifact}"
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../../.." && pwd -P)
gpu_group=$(stat -c '%g' /dev/nvmap)
docker run --rm --pull=never --network none --ipc private --read-only --runtime nvidia \
    --user "$(id -u):$(id -g)" --group-add "$gpu_group" --cap-drop ALL \
    --security-opt=no-new-privileges --pids-limit 128 --cpus=2 --memory 3900m \
    --tmpfs /tmp:rw,noexec,nosuid,size=100m --env CUDA_CACHE_DISABLE=1 \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONPATH=/bench:/assets/lelan/train:/assets/clip:/assets/deps \
    --mount "type=bind,src=$(realpath -e "$ARTIFACTS"),dst=/assets,readonly" \
    --mount "type=bind,src=$(realpath -e "$TEXT_SOURCE"),dst=/text.pth,readonly" \
    --mount "type=bind,src=$root/code/edge_benchmark,dst=/bench,readonly" \
    --mount "type=bind,src=$here/check.py,dst=/check.py,readonly" \
    --entrypoint /usr/bin/python3 sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305 -B /check.py
