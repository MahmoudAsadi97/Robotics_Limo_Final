#!/usr/bin/env bash
# Build and test a private source copy in tmpfs. Docker removes the entire overlay on exit.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
case ${1:-fixed} in
  fixed) patch_file="$here/orderly-shutdown.patch" ;;
  first) patch_file="$here/attempt-patched-1/revision.patch" ;;
  *) echo 'Usage: run-patched.sh [fixed|first]' >&2; exit 2 ;;
esac
[[ $# -le 1 ]]
root=$(cd -- "$here/../../.." && pwd -P)
scan="$here/../EXP_SCAN_009/live-20261211T113520Z-2yzahwos/result.json"
image=sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa
timeout --signal=KILL 195s docker run --init --rm --pull never --runtime runc \
  --network none --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" --pids-limit 96 --cpus 1 --memory 1400m --memory-swap 1400m --ulimit core=0 \
  --hostname limo-dds-replay --tmpfs /tmp:rw,exec,nosuid,nodev,size=160m \
  --tmpfs "/dev/fixture:rw,noexec,nosuid,nodev,size=64k,uid=$(id -u),gid=$(id -g),mode=0700" \
  --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env ROS_DOMAIN_ID=96 \
  --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$here/../EXP_STOP_DDS_011/replay.py,dst=/original.py,readonly" \
  --mount "type=bind,src=$here/../EXP_REARM_015/replay.py,dst=/fixture015.py,readonly" \
  --mount "type=bind,src=$root/code/edge_deploy/scan_interlock.py,dst=/scan_interlock.py,readonly" \
  --mount "type=bind,src=$root/code/edge_deploy/stamped_scan_interlock.py,dst=/stamped_scan_interlock.py,readonly" \
  --mount "type=bind,src=$here/route.py,dst=/route.py,readonly" --mount "type=bind,src=$scan,dst=/scans.json,readonly" \
  --mount "type=bind,src=$patch_file,dst=/orderly-shutdown.patch,readonly" \
  --mount "type=bind,src=$here/shutdown-harness.patch,dst=/shutdown-harness.patch,readonly" \
  --entrypoint /usr/bin/timeout "$image" -s TERM -k 2 185 /bin/bash -ec '
    source /opt/ros/jazzy/setup.bash
    source /opt/limo_ws/install/local_setup.bash
    cp -R /opt/limo_ws/src/limo_ros2/limo_base /tmp/base-src
    cp /route.py /tmp/route.py
    cd /tmp/base-src
    patch --fuzz=0 -p1 < /orderly-shutdown.patch >&2
    patch --fuzz=0 -p1 -d /tmp < /shutdown-harness.patch >&2
    cmake -S . -B /tmp/base-build -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release >&2
    cmake --build /tmp/base-build --target limo_base --parallel 1 >&2
    export PYTHONPATH="/:$PYTHONPATH"
    exec python3 -B /tmp/route.py'
