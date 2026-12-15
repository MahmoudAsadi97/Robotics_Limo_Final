#!/usr/bin/env bash
# Foreground camera-only publisher for the private Jazzy loopback domain. The calling supervisor
# must reserve the direct camera (including dashboard snapshot actions) first.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
mode=${1:-inspect}
seconds=${LIMO_SENSOR_SECONDS:-120}
[[ "$seconds" =~ ^[1-9][0-9]{1,2}$ ]] && ((seconds >= 20 && seconds <= 600)) || {
    echo 'LIMO_SENSOR_SECONDS must be an integer from 20 to 600.' >&2; exit 2;
}
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
args=(--init --runtime runc --pull never --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges
      --user "$(id -u):$(id -g)" --pids-limit 170 --cpus 2 --memory 1g --ulimit core=0
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=96m --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog
      --env PYTHONDONTWRITEBYTECODE=1 --workdir /tmp)
launch=(ros2 launch orbbec_camera dabai.launch.py camera_name:=camera
        color_width:=640 color_height:=480 color_format:=MJPG color_fps:=30
        depth_width:=640 depth_height:=400 depth_format:=Y11 depth_fps:=30
        enable_color:=true enable_depth:=true depth_registration:=true align_mode:=SW enable_depth_scale:=true
        enable_ir:=false enable_point_cloud:=false enable_colored_point_cloud:=false publish_tf:=true)
case "$mode" in
    inspect)
        args+=(--network none --env ROS_DOMAIN_ID=97)
        launch+=(--show-args) ;;
    run|hallway)
        [[ $(id -u) != 0 ]]
        domain=93
        if [[ "$mode" == hallway ]]; then
            python3 -B "$here/robot_profile.py" hallway >/dev/null
            domain=94
        else
            python3 -B "$here/robot_profile.py" course >/dev/null
            [[ ${ROS_DOMAIN_ID:-16} == 16 ]]
        fi
        args+=(--network host --env ROS_DOMAIN_ID=$domain --env ROS_LOCALHOST_ONLY=1 --env FASTDDS_BUILTIN_TRANSPORTS=UDPv4)
        devices=()
        for spec in '1-3.2 0557' '1-3.4 0657'; do
            read -r port product <<< "$spec"
            sys="/sys/bus/usb/devices/$port"
            [[ $(<"$sys/idVendor") == 2bc5 && $(<"$sys/idProduct") == "$product" ]]
            printf -v device '/dev/bus/usb/%03d/%03d' "$(<"$sys/busnum")" "$(<"$sys/devnum")"
            devices+=("$device")
        done
        for device in /dev/video0 /dev/video1; do
            v4l="/sys/class/video4linux/${device##*/}"
            [[ $(<"$v4l/name") == 'Dabai DC1: Dabai DC1' && "$(realpath "$v4l")" == *'/1-3.2/'* ]]
            devices+=("$device")
        done
        if owners=$(fuser "${devices[@]}" 2>&1); then
            echo "Dabai interface already in use: $owners" >&2; exit 2
        else
            fuser_rc=$?
            [[ $fuser_rc == 1 && -z "$owners" ]] || { echo "Cannot verify Dabai ownership: $owners" >&2; exit 2; }
        fi
        args+=(--group-add "$(stat -c %g /dev/video0)")
        for device in "${devices[@]}"; do args+=(--device="$device:$device:rw"); done ;;
    *) echo 'Usage: course_camera.sh [inspect|run|hallway]' >&2; exit 2 ;;
esac
# A private random name lets the EXIT trap handle a cancellation during create/start.
state_dir=$(mktemp -d)
container="limo-rgbd-${state_dir##*.}"
started=false
cleanup() {
    local rc=$?
    trap - EXIT INT TERM HUP
    if docker container inspect "$container" >/dev/null 2>&1; then
        docker stop --time 5 "$container" >/dev/null || rc=1
        if [[ -z ${LIMO_PROJECT:-} || $mode != hallway ]]; then
            docker rm -f "$container" >/dev/null || rc=1
        fi
    fi
    if [[ "$started" == true && "$mode" != inspect ]]; then
        (cd "$here" && /usr/bin/python3 -B -c 'from nearest_box import restore_preview; restore_preview()') || rc=1
        [[ -c /dev/video0 && -c /dev/video1 ]] || { echo 'Dabai V4L2 release check failed' >&2; rc=1; }
    fi
    rmdir "$state_dir"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
if [[ -n ${LIMO_PROJECT:-} && $mode == hallway ]]; then
    export LIMO_RGB="${devices[0]}" LIMO_DEPTH="${devices[1]}" LIMO_VIDEO_GID=$(stat -c %g /dev/video0)
    started=true
    bash "$here/compose_service.sh" camera "$container" -s INT -k 5 "$seconds" /bin/bash -ec \
      'source /opt/ros/jazzy/setup.bash; source /opt/limo_ws/install/local_setup.bash; exec "$@"' camera "${launch[@]}" &
    wait "$!"
    exit
fi
docker create --name "$container" --stop-signal SIGINT "${args[@]}" --entrypoint /usr/bin/timeout "$image" \
    -s INT -k 5 "$seconds" /bin/bash -ec \
    'source /opt/ros/jazzy/setup.bash; source /opt/limo_ws/install/local_setup.bash; exec "$@"' camera "${launch[@]}" >/dev/null
started=true
docker start -a "$container" &
client=$!
wait "$client"
