#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 || ( $1 != fixture && $1 != capture-approved ) ]]; then
    echo 'Usage: policy.sh fixture|capture-approved' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../../.." && pwd -P)
artifacts=${ARTIFACTS:-/home/student/limo-edge-artifacts.vaDkd2GH}
text_source=${TEXT_SOURCE:-/home/student/.local/share/limo-hybrid-profile.vwga5JqU/text-eager/clip_text_fp32.pth}
image=sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305
group=$(stat -c '%g' /dev/nvmap)
exec timeout --signal=KILL 75s docker run --rm --init -i --pull never --runtime nvidia --log-driver none \
    --hostname lelan-report-only --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --pids-limit 128 --cpus=2 --memory 3900m --memory-swap 3900m --ulimit core=0 \
    --user "$(id -u):$(id -g)" --group-add "$group" --tmpfs /tmp:rw,noexec,nosuid,nodev,size=100m \
    --env CUDA_CACHE_DISABLE=1 --env PYTHONDONTWRITEBYTECODE=1 --env HOME=/tmp \
    --env PYTHONPATH=/bench:/clip:/deps --env OPENBLAS_NUM_THREADS=1 \
    --mount "type=bind,src=$(realpath -e "$artifacts/clip"),dst=/clip,readonly" \
    --mount "type=bind,src=$(realpath -e "$artifacts/deps"),dst=/deps,readonly" \
    --mount "type=bind,src=$(realpath -e "$artifacts/exports/try2/lelan.fp16.plan"),dst=/engine.plan,readonly" \
    --mount "type=bind,src=$(realpath -e "$text_source"),dst=/text.pth,readonly" \
    --mount "type=bind,src=$root/code/edge_benchmark,dst=/bench,readonly" \
    --mount "type=bind,src=$here/../EXP_VLA_006/compute.py,dst=/policy_006.py,readonly" \
    --mount "type=bind,src=$here/policy.py,dst=/policy.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s KILL 60 /usr/bin/python3 -B /policy.py "$1"
