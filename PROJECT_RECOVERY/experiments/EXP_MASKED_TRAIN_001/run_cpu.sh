#!/usr/bin/env bash
# Offline CPU fitter/evaluator. All paths refer to explicit local artifacts.
set -euo pipefail
: "${EDGE_ASSETS:?}" "${MASKED_DATASET:?}" "${MASKED_RUN_PARENT:?}" "${SOURCE_SNAPSHOT:?}"
experiment_dir=$(cd "$(dirname "$0")" && pwd -P)
image=sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305
checkpoint_sha=654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48
stage=${1:?specify fit or score}
case "$stage" in
    fit)
        entry=finetune.py
        arguments=(/data /weights/initial.pth /work/fit --weights-sha256 "$checkpoint_sha" --provenance synthetic --device cpu --epochs 2 --batch-size 16 --seed 42)
        mode=rw ;;
    score)
        entry=evaluate_actions.py
        run_sha=$(sha256sum "$MASKED_RUN_PARENT/fit/best.pth" | cut -d' ' -f1)
        arguments=(/data /work/fit/best.pth --weights-sha256 "$run_sha" --provenance synthetic --device cpu --training-record /work/fit/training.json)
        mode=ro ;;
    *) exit 2 ;;
esac
# Constrain affinity in the process too; some Jetson kernels lack CPU bandwidth control.
docker run --rm --pull=never --runtime runc --network none --read-only \
    --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges \
    --pids-limit 128 --memory 3g --memory-swap 3g --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --env CUDA_VISIBLE_DEVICES= --env NVIDIA_VISIBLE_DEVICES=void --env PYTHONDONTWRITEBYTECODE=1 \
    --env OMP_NUM_THREADS=2 --env OPENBLAS_NUM_THREADS=2 --env MKL_NUM_THREADS=2 \
    --env PYTHONPATH=/upstream/train:/clip:/deps:/source/code/demonstrations \
    --volume "$SOURCE_SNAPSHOT:/source:ro" --volume "$EDGE_ASSETS/lelan:/upstream:ro" \
    --volume "$EDGE_ASSETS/clip:/clip:ro" --volume "$EDGE_ASSETS/deps:/deps:ro" \
    --volume "$EDGE_ASSETS/lelan_finetuned.pth:/weights/initial.pth:ro" \
    --volume "$MASKED_DATASET:/data:ro" --volume "$MASKED_RUN_PARENT:/work:$mode" \
    --volume "$experiment_dir/measure_process.py:/measure.py:ro" \
    --entrypoint /usr/bin/python3 "$image" -B /measure.py "/source/code/demonstrations/$entry" "${arguments[@]}"
