#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"/../../../testing/integration
docker run --rm -i --init --pull never --runtime runc --network none --read-only --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" --pids-limit 98 --memory 900m --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env LIMO_ROBOT_LABEL=LM-003520 --env LIMO_REGISTERED_DEPTH=color \
    --mount "type=bind,src=$PWD,dst=/project/testing/integration,readonly" \
    --mount "type=bind,src=$(realpath ../replay),dst=/project/testing/replay,readonly" \
    --mount "type=bind,src=$(realpath ../../PROJECT_RECOVERY/config),dst=/project/PROJECT_RECOVERY/config,readonly" \
    --mount "type=bind,src=/home/student/limo-map-params.JROG26XV,dst=/course,readonly" --env OPENBLAS_NUM_THREADS=1 \
    --mount "type=bind,src=$(realpath ../../PROJECT_RECOVERY/experiments/EXP_DIRECTION_064),dst=/project/PROJECT_RECOVERY/experiments/EXP_DIRECTION_064,readonly" \
    --mount "type=bind,src=$HOME/.local/state/limo-nav/20261215-195548-limo-b77799285db6.log,dst=$HOME/.local/state/limo-nav/20261215-195548-limo-b77799285db6.log,readonly" \
    --mount "type=bind,src=$HOME/.local/state/limo-nav/20261215-171851-limo-c6d9bb00b7a3.log,dst=$HOME/.local/state/limo-nav/20261215-171851-limo-c6d9bb00b7a3.log,readonly" \
    --mount "type=bind,src=$HOME/.local/state/limo-nav/20261215-180555-limo-17026a6dbb35.log,dst=$HOME/.local/state/limo-nav/20261215-180555-limo-17026a6dbb35.log,readonly" \
    --mount "type=bind,src=$HOME/.local/state/limo-nav/sensor-tf-4yr7ebaj/depth_scan.npz,dst=$HOME/.local/state/limo-nav/sensor-tf-4yr7ebaj/depth_scan.npz,readonly" \
    --mount "type=bind,src=$HOME/.local/state/limo-nav/sensor-tf-qjj36x99/depth_scan.npz,dst=$HOME/.local/state/limo-nav/sensor-tf-qjj36x99/depth_scan.npz,readonly" \
    --entrypoint /bin/bash sha256:02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb -ec 'source /opt/ros/jazzy/setup.bash
    source /opt/limo_ws/install/local_setup.bash
    source /course/install/local_setup.bash
    cd /project/testing/integration
    export PYTHONPATH=/project/testing/integration:$PYTHONPATH
    python3 -B -m unittest -q test_speed_gate test_course_telemetry test_directional_clearance
    python3 -B /project/PROJECT_RECOVERY/experiments/EXP_DIRECTION_064/ros_check.py'
