#!/usr/bin/env bash
# File-only tests. Synthetic MCAP integration needs mcap-ros2-support in the selected interpreter.
set -euo pipefail
cd "$(dirname "$0")/../.."
python_bin=${PYTHON_BIN:-python3}
for suite in code/edge_benchmark code/edge_deploy code/demonstrations testing/evaluation testing/replay testing/perception testing/integration PROJECT_RECOVERY/scripts; do
    "$python_bin" -B -m unittest discover -s "$suite" -v
done
