#!/usr/bin/env bash
set -euo pipefail
dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
profile=${1:-stock}
case "$profile" in
  stock|scoped) ;;
  *) exit 2 ;;
esac
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
timeout --signal=INT --kill-after=5s 38s docker run --rm --init --pull never --runtime runc \
  --hostname sensor-launch-fixture --network none --ipc private --read-only --cap-drop ALL \
  --security-opt no-new-privileges --cpus 2 --memory 1g --pids-limit 170 --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,nosuid,nodev,size=96m --env HOME=/tmp --env ROS_DOMAIN_ID=94 \
  --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env ROS_LOG_DIR=/tmp/roslog --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$dir/fixture.py,dst=/fixture.py,readonly" \
  --env "LIMO_FIXTURE_PROFILE=$profile" --mount "type=bind,src=$dir/profile.py,dst=/profile.py,readonly" \
  --entrypoint /bin/bash "$image" -c 'source /opt/ros/jazzy/setup.bash && source /opt/limo_ws/install/local_setup.bash && exec timeout --signal=TERM --kill-after=2s 27s python3 /profile.py'
