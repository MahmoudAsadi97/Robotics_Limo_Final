#!/usr/bin/env bash
# Evaluate one local image with the pinned detector and text-conditioned policy.
set -euo pipefail
if [[ $# != 2 ]]; then
    echo 'Usage: run_instruction.sh /path/to/frame.jpg "Approach the cup."' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
export ARTIFACTS=${ARTIFACTS:-/home/student/limo-edge-artifacts.vaDkd2GH}
export TEXT_SOURCE=${TEXT_SOURCE:-/home/student/.local/share/limo-hybrid-profile.vwga5JqU/text-eager/clip_text_fp32.pth}
ref_tree=${REF_TREE:-/home/student/.local/share/limo-nav-reference-review-i5_gflxg/backup/Labo_ROS_Mahmoud_Tofa_Oscar}
packages=${OFFLINE_PACKAGES:-/home/student/.local/share/limo-nav-offline-20261211/packages}
export PYTHONPATH="$packages${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -B "$here/instruction.py" --model "${DETECTOR_ONNX:-$ref_tree/saved_image_test/detector.onnx}" --image "$1" --prompt "$2"
