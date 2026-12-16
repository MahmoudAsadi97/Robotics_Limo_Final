#!/usr/bin/env bash
# Start the LeLaN policy server in the local GPU image. No network, no devices except the GPU,
# read-only code and weights. The socket appears in $SOCKET_DIR/policy.sock.
#
#   ARTIFACTS=~/limo-edge-artifacts.vaDkd2GH \
#   WEIGHTS=lelan_finetuned.pth CHECKPOINT_SHA256=654fa4f4... \
#   PRECISION=fp32 SOCKET_DIR=~/vla-socket bash code/vla_drive/run_policy_server.sh
set -eu
: "${ARTIFACTS:?directory with the checkpoint, lelan, clip and deps}"
: "${CHECKPOINT_SHA256:?expected SHA-256 of the weights}"
: "${SOCKET_DIR:?directory for policy.sock}"
WEIGHTS="${WEIGHTS:-lelan_finetuned.pth}"
PRECISION="${PRECISION:-fp32}"
IMAGE="${LOCAL_GPU_IMAGE:-dustynv/nanoowl:r35.4.1}"
root=$(cd "$(dirname "$0")/.." && pwd -P)
artifacts=$(cd "$ARTIFACTS" && pwd -P)
weights_dir=$(cd "$(dirname "$artifacts/$WEIGHTS")" && pwd -P)
mkdir -p "$SOCKET_DIR"
sockets=$(cd "$SOCKET_DIR" && pwd -P)
gpu_group=$(stat -c '%g' /dev/nvmap)
exec docker run --rm --pull=never --network none --read-only --runtime nvidia --oom-score-adj 1000 \
    --name "vla-policy-$$" --user "$(id -u):$(id -g)" --group-add "$gpu_group" --cap-drop ALL \
    --security-opt=no-new-privileges --pids-limit 128 --memory 4g \
    --tmpfs /tmp:rw,noexec,nosuid,size=128m --env PYTHONDONTWRITEBYTECODE=1 \
    --env PYTHONPATH=/assets/lelan/train:/assets/clip:/assets/deps \
    --volume "$artifacts:/assets:ro" --volume "$weights_dir:/weights:ro" \
    --volume "$root:/code:ro" --volume "$sockets:/sock:rw" \
    --entrypoint /usr/bin/python3 "$IMAGE" -B /code/vla_drive/policy_server.py \
    --weights "/weights/$(basename "$WEIGHTS")" --sha256 "$CHECKPOINT_SHA256" \
    --socket /sock/policy.sock --precision "$PRECISION"
