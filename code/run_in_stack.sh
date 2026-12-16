#!/usr/bin/env bash
# Run a project ROS tool inside a Jazzy container on the robot stack's DDS graph (see stack_net.sh:
# LIMO_STACK=limo-nav, the default, joins ~/limo_nav's private "ros" network; LIMO_STACK=host uses the
# host network). Host Foxy processes cannot see either stack; this wrapper is the supported way.
#
#   ROS_DOMAIN_ID=16 OUT=~/motion-checks bash code/run_in_stack.sh code/motion_check/motion_check.py preflight --out /out
#   ROS_DOMAIN_ID=16 OUT=~/vla-trials SOCKET_DIR=~/vla-socket \
#       bash code/run_in_stack.sh code/vla_drive/vla_node.py --socket /sock/policy.sock --out /out ...
#
# Inside the container the repository is /project (read-only), OUT is /out and SOCKET_DIR is /sock.
# Optional: LOCAL_ROS_IMAGE (default ros2-jazzy-limo:20260929), LIMO_STACK, LIMO_NETWORK, LIMO_DISCOVERY.
set -euo pipefail
script=${1:?usage: run_in_stack.sh <tool.py> [args...]}
shift
: "${OUT:?set OUT to a directory for reports}"
here=$(cd "$(dirname "$0")" && pwd -P)
root=$(cd "$here/.." && pwd -P)
source "$here/stack_net.sh"
mkdir -p "$OUT"
out=$(cd "$OUT" && pwd -P)
mounts=(--mount "type=bind,src=$root,dst=/project,readonly" --mount "type=bind,src=$out,dst=/out")
if [ -n "${SOCKET_DIR:-}" ]; then mounts+=(--mount "type=bind,src=$(cd "$SOCKET_DIR" && pwd -P),dst=/sock"); fi
tty=(); if [ -t 0 ]; then tty=(-it); else tty=(-i); fi
exec docker run --rm --init "${tty[@]}" --pull=never --read-only "${ros_net[@]}" \
    --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m "${mounts[@]}" \
    --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env PYTHONDONTWRITEBYTECODE=1 --env FIXTURE_TEST_NETWORK \
    --entrypoint /bin/bash "${LOCAL_ROS_IMAGE:-ros2-jazzy-limo:20260929}" \
    -c 'source /opt/ros/jazzy/setup.bash; exec python3 -B "/project/$0" "$@"' "$script" "$@"
