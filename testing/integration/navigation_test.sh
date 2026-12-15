#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
test -S "${LIMO_BENCH:?use navigation_view.py}/telemetry"
entry=navigation_bench.py
if [[ ${2:-} == passive ]]; then entry=passive_stack.py; fi
exec bash "$here/compose_service.sh" navigation-test "${LIMO_PROJECT:?}-navigation" -k 8 270 /bin/bash -ec '
source /opt/ros/jazzy/setup.bash
source /opt/limo_ws/install/local_setup.bash
source /course/install/local_setup.bash
export PYTHONPATH=/project/testing/integration:$PYTHONPATH
exec python3 -u "/project/testing/integration/$2" "$1" "$3"' test "${1:-black box}" "$entry" "${2:-room}"
