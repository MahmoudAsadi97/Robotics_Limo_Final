#!/usr/bin/env bash
# Compute-only isolated rehearsal. Select no real devices and expose only read-only fixtures.
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
tmp=$(mktemp -d)
trap 'rm -f -- "$tmp/fixture.jpg"; rmdir -- "$tmp"' EXIT
python3 - "$tmp/fixture.jpg" <<'PY'
from PIL import Image
import sys
Image.new("RGB",(8,8),(80,40,120)).save(sys.argv[1],"JPEG",quality=90)
PY
image_id=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
docker image inspect "$image_id" >/dev/null
timeout --signal=INT --kill-after=8s 50s docker run --rm --init --pull never --runtime runc \
    --network none --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges \
    --cpus 1 --memory 500m --pids-limit 120 --user "$(id -u):$(id -g)" \
    --tmpfs /tmp:rw,nosuid,nodev,size=64m --env HOME=/tmp --env ROS_DOMAIN_ID=92 \
    --env ROS_LOCALHOST_ONLY=1 --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$repo/testing/recording/dds_fixture.py,dst=/fixture/dds_fixture.py,readonly" \
    --mount "type=bind,src=$repo/code/demonstrations/record_plan.py,dst=/fixture/record_plan.py,readonly" \
    --mount "type=bind,src=$tmp/fixture.jpg,dst=/fixture.jpg,readonly" \
    --entrypoint /bin/bash "$image_id" -c 'source /opt/ros/jazzy/setup.bash && exec python3 /fixture/dds_fixture.py'
