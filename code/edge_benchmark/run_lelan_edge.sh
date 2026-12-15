#!/usr/bin/env bash
# Run one measured process using an existing Jetson GPU image and read-only input artifacts.
set -eu
if [ "$#" -ne 4 ]; then
    echo "Usage: ARTIFACTS=<directory> LOCAL_GPU_IMAGE=<local image> CHECKPOINT_SHA256=<digest> $0 <runs-directory> <new-block-name> <fp32|amp-fp16> <model-only|decoded-rgb-to-actions>" >&2
    exit 2
fi
: "${ARTIFACTS:?set the directory containing the inputs, checkpoint and upstream sources}"
: "${LOCAL_GPU_IMAGE:?set the ID or tag of a compatible local GPU image}"
: "${CHECKPOINT_SHA256:?set the expected SHA-256 digest}"
root_dir=$(cd "$(dirname "$0")" && pwd -P)
artifacts_dir=$(cd "$ARTIFACTS" && pwd -P)
output_dir=$(cd "$1" && pwd -P)
block="$2"
case "$block" in ""|.|..|*/*) echo "Expected a new single component block name" >&2; exit 2;; esac
gpu_group=$(stat -c '%g' /dev/nvmap)
case " $(id -G) " in *" $gpu_group "*) ;; *) echo "Current account lacks the GPU device group" >&2; exit 2;; esac
docker run --rm --pull=never --network none --read-only --runtime nvidia \
    --user "$(id -u):$(id -g)" --group-add "$gpu_group" --cap-drop ALL \
    --security-opt=no-new-privileges --pids-limit 128 --memory 4g \
    --tmpfs /tmp:rw,noexec,nosuid,size=128m --env CUDA_CACHE_DISABLE=1 \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONPATH=/assets/lelan/train:/assets/clip:/assets/deps \
    --volume "$artifacts_dir:/assets:ro" --volume "$root_dir:/bench:ro" \
    --volume "$output_dir:/out:rw" --entrypoint /usr/bin/python3 "$LOCAL_GPU_IMAGE" \
    -B /bench/lelan_edge.py --weights "/assets/${WEIGHTS_NAME:-lelan_finetuned.pth}" \
    --sha256 "$CHECKPOINT_SHA256" --inputs "/assets/${INPUTS_NAME:-public}" \
    --out "/out/$block" --precision "$3" --scope "$4" \
    --warmup "${WARMUP:-16}" --runs "${RUNS:-80}"
