#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../.." && pwd -P)
assets=${NANOOWL_ASSETS:-/home/student/nanoowl-engines}
duration=65
worker=box_detector.py
case ${1:-} in
    --watch) worker=scene_probe.py; duration=650 ;;
    --scene) worker=scene_probe.py; shift ;;
    --resident) duration=900 ;;
    '') ;;
    *) exit 2 ;;
esac
if [[ -n ${LIMO_PROJECT:-} && ${1:-} == --watch ]]; then
    export LIMO_ASSETS="$assets" LIMO_GPU_GID=$(stat -c %g /dev/nvmap)
    exec bash "$here/compose_service.sh" vision "$LIMO_PROJECT-vision" -s TERM -k 2 "$duration" \
        /usr/bin/python3 -B "/worker/$worker" "$@"
fi
exec docker run --init --rm -i --pull never --runtime nvidia --network none --ipc private --log-driver none \
    --read-only --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" --group-add "$(stat -c %g /dev/nvmap)" \
    --hostname lelan-report-only --cpus 2 --pids-limit 128 --memory 3900m --memory-swap 3900m --ulimit core=0 \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=100m --env HOME=/tmp --env TRANSFORMERS_CACHE=/cache --env HF_HUB_OFFLINE=1 \
    --env PYTHONPATH=/opt/nanoowl --env TRANSFORMERS_OFFLINE=1 --env CUDA_CACHE_DISABLE=1 --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$assets/hf-cache,dst=/cache,readonly" \
    --mount "type=bind,src=$assets/owl_image_encoder_patch32.engine,dst=/engine.plan,readonly" \
    --mount "type=bind,src=$root/PROJECT_RECOVERY/experiments/EXP_VLA_006/compute.py,dst=/worker/compute.py,readonly" \
    --mount "type=bind,src=$here/$worker,dst=/worker/$worker,readonly" \
    --entrypoint /usr/bin/timeout sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305 \
    -s TERM -k 2 "$duration" /usr/bin/python3 -B "/worker/$worker" "$@"
