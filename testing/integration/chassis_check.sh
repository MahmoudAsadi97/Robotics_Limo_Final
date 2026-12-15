#!/usr/bin/env bash
# No physical mode. Test the prepared overlay on a private simulated serial device.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
stack=$(realpath -e "${1:?Supply the directory from final_prepare.sh}")
mode=${2:-short}
case "$mode" in
  short) limit=25 ;;
  four-metres) limit=75 ;;
  safety) limit=60 ;;
  *) echo 'Use short, safety or four-metres' >&2; exit 2 ;;
esac
test -x "$stack/install/limo_base/lib/limo_base/limo_base"
test -f "$stack/guard.yaml"
image=$(python3 -B "$here/robot_profile.py" offline-image)
echo "Offline chassis check · $image"
sha256sum "$stack/install/limo_base/lib/limo_base/limo_base" "$stack/guard.yaml"
docker run --rm --init --pull never --runtime runc --network none --ipc private --read-only \
  --cap-drop ALL --security-opt no-new-privileges --pids-limit 300 --cpus 3 --memory 2g \
  --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,noexec,nosuid,nodev,size=96m \
  --tmpfs "/dev/fixture:rw,noexec,nosuid,nodev,size=64k,uid=$(id -u),gid=$(id -g),mode=0700" \
  --env BENCH_MODE="$mode" --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env ROS_DOMAIN_ID=96 \
  --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$stack/install,dst=/course/install,readonly" \
  --mount "type=bind,src=$stack/guard.yaml,dst=/guard.yaml,readonly" \
  --mount "type=bind,src=$here/chassis_check.py,dst=/check.py,readonly" \
  --mount "type=bind,src=$here/chassis_nodes.py,dst=/chassis_nodes.py,readonly" \
  --mount "type=bind,src=$here/safety_check.py,dst=/safety_check.py,readonly" \
  --entrypoint /usr/bin/timeout "$image" -k 3 "$limit" /bin/bash -ec '
    source /opt/ros/jazzy/setup.bash
    source /opt/limo_ws/install/local_setup.bash
    source /course/install/local_setup.bash
    exec python3 -u /check.py'
