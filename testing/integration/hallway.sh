#!/usr/bin/env bash
# No default sensor launch. Foxy message classes only, no host ROS node.
set -eo pipefail
cd "$(dirname "$0")"
source /opt/ros/foxy/setup.bash
export OPENBLAS_NUM_THREADS=1
exec /usr/bin/python3 -B hallway.py "$@"
