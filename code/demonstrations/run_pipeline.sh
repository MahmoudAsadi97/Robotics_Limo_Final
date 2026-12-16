#!/usr/bin/env bash
# Recorded demonstrations -> dataset -> pretrained score -> fine-tune -> fine-tuned score -> comparison.
# Everything runs offline in the local GPU image with no network and no devices except the GPU.
#
#   export EDGE_ASSETS=~/limo-edge-artifacts.vaDkd2GH     # lelan/ clip/ deps/ and the checkpoint
#   export MCAP_DEPS=~/limo-mcap-deps                     # mcap, mcap_ros2, lz4, zstandard
#   export INDEX=~/demos/index.csv                        # trajectory_id,group_id,bag,instruction (bags relative to it)
#   export RUN=~/demo-runs/run-01                         # new directory for this run
#   bash code/demonstrations/run_pipeline.sh all          # or one stage: prepare baseline finetune evaluate compare
#
# Optional: WEIGHTS (initial checkpoint, default $EDGE_ASSETS/lelan_finetuned.pth), WEIGHTS_SHA256,
# RGB_TOPIC, ACTION_TOPIC, INSTRUCTION_TOPIC, MAX_ACTION_AGE_MS (200), EPOCHS (10), SEED (42),
# PROVENANCE (physical), DEVICE (cuda), LOCAL_GPU_IMAGE.
set -euo pipefail
stage=${1:?usage: run_pipeline.sh all|prepare|baseline|finetune|evaluate|compare}
: "${EDGE_ASSETS:?}" "${RUN:?}"
code=$(cd "$(dirname "$0")/.." && pwd -P)
assets=$(cd "$EDGE_ASSETS" && pwd -P)
WEIGHTS=${WEIGHTS:-$assets/lelan_finetuned.pth}
WEIGHTS_SHA256=${WEIGHTS_SHA256:-$(sha256sum "$WEIGHTS" | cut -d' ' -f1)}
RGB_TOPIC=${RGB_TOPIC:-/camera/color/image_raw/compressed}
ACTION_TOPIC=${ACTION_TOPIC:-/nav/teleop_cmd_vel}
INSTRUCTION_TOPIC=${INSTRUCTION_TOPIC:-/instruction}
MAX_ACTION_AGE_MS=${MAX_ACTION_AGE_MS:-200}
EPOCHS=${EPOCHS:-10}
SEED=${SEED:-42}
PROVENANCE=${PROVENANCE:-physical}
DEVICE=${DEVICE:-cuda}
IMAGE=${LOCAL_GPU_IMAGE:-dustynv/nanoowl:r35.4.1}
mkdir -p "$RUN"
run=$(cd "$RUN" && pwd -P)
weights_dir=$(cd "$(dirname "$WEIGHTS")" && pwd -P)
weights_name=$(basename "$WEIGHTS")

container() {  # container <extra docker args...> -- <python args...>
    local extra=()
    while [ "$1" != -- ]; do extra+=("$1"); shift; done
    shift
    local gpu=()
    if [ "$DEVICE" = cuda ]; then gpu=(--runtime nvidia --group-add "$(stat -c '%g' /dev/nvmap)"); fi
    docker run --rm --pull=never --network none --read-only "${gpu[@]}" \
        --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges \
        --pids-limit 128 --memory 5g --tmpfs /tmp:rw,noexec,nosuid,size=256m \
        --env PYTHONDONTWRITEBYTECODE=1 --env OMP_NUM_THREADS=2 \
        --env PYTHONPATH=/assets/lelan/train:/assets/clip:/assets/deps:/mcap:/code/demonstrations:/code/edge_benchmark \
        --volume "$assets:/assets:ro" --volume "$code:/code:ro" --volume "$weights_dir:/weights:ro" \
        --volume "$run:/run:rw" "${extra[@]}" --entrypoint /usr/bin/python3 "$IMAGE" -B "$@"
}

prepare() {
    : "${INDEX:?set INDEX to the trajectory index CSV}" "${MCAP_DEPS:?set MCAP_DEPS}"
    local index_dir; index_dir=$(cd "$(dirname "$INDEX")" && pwd -P)
    container --volume "$index_dir:/recordings:ro" --volume "$(cd "$MCAP_DEPS" && pwd -P):/mcap:ro" -- \
        /code/demonstrations/prepare.py "/recordings/$(basename "$INDEX")" /run/dataset \
        --rgb-topic "$RGB_TOPIC" --action-topic "$ACTION_TOPIC" --instruction-topic "$INSTRUCTION_TOPIC" \
        --max-action-age-ms "$MAX_ACTION_AGE_MS" --seed "$SEED" --provenance "$PROVENANCE" --masked-tails
    python3 - "$run/dataset/manifest.json" <<'EOF'
import collections, json, sys
m = json.load(open(sys.argv[1]))
split = collections.Counter(t['split'] for t in m['trajectories'])
windows = collections.Counter()
for t in m['trajectories']:
    windows[t['split']] += t['windows']
print('dataset:', dict(split), 'trajectories;', dict(windows), 'windows')
EOF
}

baseline() {
    container -- /code/demonstrations/evaluate_actions.py /run/dataset "/weights/$weights_name" \
        --weights-sha256 "$WEIGHTS_SHA256" --provenance "$PROVENANCE" --device "$DEVICE" \
        --external-baseline > "$run/eval_pretrained.json"
    echo "pretrained held-out score: $run/eval_pretrained.json"
}

finetune() {
    container -- /code/demonstrations/finetune.py /run/dataset "/weights/$weights_name" /run/finetune \
        --weights-sha256 "$WEIGHTS_SHA256" --provenance "$PROVENANCE" --device "$DEVICE" \
        --epochs "$EPOCHS" --seed "$SEED"
    echo "fine-tuned checkpoint: $run/finetune/best.pth ($(sha256sum "$run/finetune/best.pth" | cut -d' ' -f1))"
}

evaluate() {
    local sha; sha=$(sha256sum "$run/finetune/best.pth" | cut -d' ' -f1)
    container -- /code/demonstrations/evaluate_actions.py /run/dataset /run/finetune/best.pth \
        --weights-sha256 "$sha" --provenance "$PROVENANCE" --device "$DEVICE" \
        --training-record /run/finetune/training.json > "$run/eval_finetuned.json"
    echo "fine-tuned held-out score: $run/eval_finetuned.json"
}

compare() {
    python3 - "$run" <<'EOF'
import json, sys
from pathlib import Path
run = Path(sys.argv[1])
rows = []
for label, name in (('pretrained', 'eval_pretrained.json'), ('fine-tuned', 'eval_finetuned.json')):
    data = json.loads((run / name).read_text())
    per = data['per_trajectory']
    first = [sum(r['first_action_mae'][i] * r['windows'] for r in per) / sum(r['windows'] for r in per) for i in range(2)]
    horizon = [sum(r['horizon_mae'][i] for r in per) / len(per) for i in range(2)]
    rows.append((label, len(per), first, horizon, data['weights_sha256'][:12]))
print(f"{'model':12s} {'test traj':>9s} {'first v MAE':>12s} {'first w MAE':>12s} {'horizon v':>10s} {'horizon w':>10s}  weights")
for label, n, first, horizon, sha in rows:
    print(f"{label:12s} {n:9d} {first[0]:12.4f} {first[1]:12.4f} {horizon[0]:10.4f} {horizon[1]:10.4f}  {sha}")
summary = dict(rows=[dict(model=r[0], test_trajectories=r[1], first_action_mae=r[2], horizon_mae=r[3], weights=r[4]) for r in rows])
(run / 'comparison.json').write_text(json.dumps(summary, indent=2) + '\n')
print('units: m/s and rad/s; lower is better.', run / 'comparison.json')
EOF
}

case "$stage" in
    prepare|baseline|finetune|evaluate|compare) "$stage" ;;
    all) prepare; baseline; finetune; evaluate; compare ;;
    *) echo "unknown stage $stage" >&2; exit 2 ;;
esac
