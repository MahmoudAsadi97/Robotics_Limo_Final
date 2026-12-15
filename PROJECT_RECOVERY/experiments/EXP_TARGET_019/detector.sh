#!/usr/bin/env bash
set -euo pipefail
[[ $# == 1 && ( $1 == fixture || $1 == capture-approved ) ]]
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
image=sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305
model=/home/student/.local/share/limo-nav-reference-review-i5_gflxg/backup/Labo_ROS_Mahmoud_Tofa_Oscar/saved_image_test/detector.onnx
packages=/home/student/.local/share/limo-nav-offline-20261211/packages
exec timeout --signal=KILL 70s docker run --rm --init -i --pull never --runtime runc --network none \
  --ipc private --log-driver none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 64 --memory 700m --cpus=2 --ulimit core=0 --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=24m --env HOME=/tmp --env PYTHONPATH=/packages \
  --env OPENBLAS_NUM_THREADS=1 --env OMP_NUM_THREADS=1 \
  --mount "type=bind,src=$model,dst=/detector.onnx,readonly" \
  --mount "type=bind,src=$packages,dst=/packages,readonly" \
  --mount "type=bind,src=$here/../../../testing/evaluation/replay_stationary.py,dst=/prep.py,readonly" \
  --mount "type=bind,src=$here/detect.py,dst=/detect.py,readonly" \
  --entrypoint /usr/bin/timeout "$image" -s KILL 55 /usr/bin/python3 -B /detect.py "$1"
