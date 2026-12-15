#!/usr/bin/env bash
set -euo pipefail
dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
observer=$(realpath "$dir/../../scripts/sensor_health.py")
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
timeout --signal=INT --kill-after=5s 45s docker run --rm --init --pull never --runtime runc \
  --hostname sensor-observer-fixture --network none --ipc private --read-only --cap-drop ALL \
  --security-opt no-new-privileges --cpus 1 --memory 500m --pids-limit 120 --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,nosuid,nodev,size=64m --env HOME=/tmp --env ROS_DOMAIN_ID=92 --env ROS_LOCALHOST_ONLY=1 \
  --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$dir/fixture.py,dst=/fixture/fixture.py,readonly" \
  --mount "type=bind,src=$observer,dst=/fixture/sensor_health.py,readonly" \
  --entrypoint /bin/bash "$image" -c 'source /opt/ros/jazzy/setup.bash && exec python3 /fixture/fixture.py'
