#!/usr/bin/env bash
# File-only runtime. Uses an existing local image and externally restored model artifacts.
set -euo pipefail
if (( $# != 4 )); then
    echo "Usage: run_hybrid_study.sh memory|timing checkpoint|clip-text-v1 NEW_BLOCK OUTPUT_PARENT" >&2
    exit 2
fi
: "${ARTIFACTS:?directory with pinned upstream sources and checkpoint}" "${LOCAL_GPU_IMAGE:?existing local image}"
: "${ENGINE:?path to the local TensorRT engine}" "${TEXT_SOURCE:?path to checkpoint or compact text weights}"
: "${TEXT_SHA256:?verified text source hash}" "${ENGINE_SHA256:?verified engine hash}" "${INPUTS:?pinned input directory}"
: "${REFERENCE:?path to verified hybrid CPU action horizons}" "${REFERENCE_SHA256:?verified reference hash}"
mode=$1
format=$2
block=$3
output=$(realpath -e -- "$4")
case "$format" in checkpoint|clip-text-v1) ;; *) echo "Invalid text source format" >&2; exit 2;; esac
case "$block" in ''|.|..|*/*) echo "Choose a new single-component block name" >&2; exit 2;; esac
if [[ -e "$output/$block" || -e "$output/$block-console.txt" ]]; then
    echo "Block already exists" >&2; exit 2
fi
root=$(cd "$(dirname "$0")/.." && pwd -P)
group=$(stat -c '%g' /dev/nvmap)
case " $(id -G) " in *" $group "*) ;; *) echo "GPU access unavailable under current account" >&2; exit 2;; esac
command=(/code/edge_deploy/trt_memory.py --text-format "$format" --text-source /text.pth
    --text-sha256 "$TEXT_SHA256" --engine /engine.plan --engine-sha256 "$ENGINE_SHA256"
    --inputs /inputs --reference /reference.json --reference-sha256 "$REFERENCE_SHA256" --out "/out/$block")
case "$mode" in
    memory) ;;
    timing) command=(/code/edge_benchmark/lelan_hybrid.py --text-format "$format" --text-source /text.pth
        --text-source-sha256 "$TEXT_SHA256" --engine /engine.plan --engine-sha256 "$ENGINE_SHA256"
        --inputs /inputs --out "/out/$block" --warmup-cycles 2 --timed-cycles 10);;
    *) echo "Expected memory or timing" >&2; exit 2;;
esac
cpu_binding=()
if [[ -n ${STUDY_CPUSET:-} ]]; then cpu_binding=(--cpuset-cpus "$STUDY_CPUSET"); fi
# realpath -e rejects a missing source instead of letting Docker create it.
docker run --rm --pull=never --network none --read-only --runtime nvidia \
    --user "$(id -u):$(id -g)" --group-add "$group" --cap-drop ALL \
    --security-opt=no-new-privileges --pids-limit 128 --cpus=2 "${cpu_binding[@]}" --memory 3900m \
    --tmpfs /tmp:rw,noexec,nosuid,size=100m --env CUDA_CACHE_DISABLE=1 \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONPATH=/assets/lelan/train:/assets/clip:/assets/deps \
    --volume "$(realpath -e "$ARTIFACTS"):/assets:ro" --volume "$(realpath -e "$INPUTS"):/inputs:ro" \
    --volume "$(realpath -e "$ENGINE"):/engine.plan:ro" --volume "$(realpath -e "$TEXT_SOURCE"):/text.pth:ro" \
    --volume "$(realpath -e "$REFERENCE"):/reference.json:ro" --volume "$root:/code:ro" --volume "$output:/out:rw" \
    --entrypoint /usr/bin/python3 "$LOCAL_GPU_IMAGE" -B "${command[@]}" > "$output/$block-console.txt" 2>&1
