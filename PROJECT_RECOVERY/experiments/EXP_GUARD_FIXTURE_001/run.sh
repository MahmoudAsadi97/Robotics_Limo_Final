#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
image_id=sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa
timeout --signal=INT --kill-after=4s 25s docker run --rm --init --pull never --runtime runc \
    --network none --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges \
    --cpus 1 --memory 500m --pids-limit 120 --user "$(id -u):$(id -g)" \
    --tmpfs /tmp:rw,nosuid,nodev,size=64m --env HOME=/tmp --env ROS_DOMAIN_ID=94 \
    --env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$here/fixture.py,dst=/fixture.py,readonly" \
    --entrypoint /bin/bash "$image_id" -c 'source /opt/ros/jazzy/setup.bash && source /opt/limo_ws/install/local_setup.bash && exec python3 /fixture.py'
