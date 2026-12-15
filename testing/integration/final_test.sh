#!/usr/bin/env bash
# Start a single explicitly selected component. Check is read-only.
set -eo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../.." && pwd -P)
mode=${1:-check}
domain=${ROS_DOMAIN_ID:-$(awk -F= '$1=="ROS_DOMAIN_ID"{print $2; exit}' /etc/limo/robot.env)}
network=(--network host)
terminal=()
runner=()
entry=final_mission.py
extra=()
if [[ $mode == rehearse-search ]]; then
    [[ ($# == 2 || $# == 3) && -n "$2" ]] || { echo 'Supply one quoted instruction and an optional layout.' >&2; exit 2; }
    case ${3:-corner} in
        corner|junction|partition) extra=("$2" "${3:-corner}") ;;
        *) echo 'Use corner, junction or partition.' >&2; exit 2 ;;
    esac
elif [[ $mode == check || $mode == mission ]]; then
    if [[ $# -gt 1 ]]; then
        [[ $# == 3 && $2 == --instruction && -n "$3" ]] || exit 2
        extra=(--instruction "$3")
    fi
fi
case "$mode" in
    sensors)
        source /opt/ros/foxy/setup.bash
        export ROS_DOMAIN_ID=16
        shift
        exec /usr/bin/python3 -B "$here/course_sensors.py" "$@" ;;
    vision)
        source /opt/ros/foxy/setup.bash
        export ROS_DOMAIN_ID="$domain"
        shift
        exec /usr/bin/python3 -B "$here/final_vision.py" "$@" ;;
    rehearse|rehearse-search)
        network=(--network none); domain=97; entry=final_fixture.py ;;
    clearance) domain=93; entry=course_clearance.py ;;
    check) domain=${LIMO_COURSE_DOMAIN:-93} ;;
    mission)
        domain=${LIMO_COURSE_DOMAIN:-93}
        python3 -B "$here/robot_profile.py" course >/dev/null
        [[ -t 0 ]] || { echo 'Physical launch requires a supervised terminal.' >&2; exit 2; }
        terminal=(-it --mount 'type=bind,src={supervisor_dir},dst=/supervisor,readonly')
        runner=(/usr/bin/python3 -B "$here/final_supervisor.py") ;;
    *) echo 'Usage: final_test.sh [check|clearance|sensors|vision|rehearse|rehearse-search|mission]' >&2; exit 2 ;;
esac
args=(--rm --init --pull never --runtime runc --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges
      --user "$(id -u):$(id -g)" --pids-limit 160 --memory 1g --tmpfs /tmp:rw,noexec,nosuid,nodev,size=96m
      --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env ROS_DOMAIN_ID="$domain" --env PYTHONDONTWRITEBYTECODE=1
      --mount "type=bind,src=$here,dst=/project/testing/integration,readonly"
      --mount "type=bind,src=$root/testing/replay,dst=/project/testing/replay,readonly"
      --mount "type=bind,src=$root/PROJECT_RECOVERY/config/safety.example.json,dst=/project/PROJECT_RECOVERY/config/safety.example.json,readonly")
if [[ "$mode" == rehearse || "$mode" == rehearse-search ]]; then
    image=$(python3 -B "$here/robot_profile.py" offline-image)
else
    [[ "$domain" != 16 ]] || { echo 'Domain 16 hosts the Foxy dashboard. Use the Jazzy course domain.' >&2; exit 2; }
    # This image includes CycloneDDS, which receives the scanner across private container IPC.
    image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
    args+=(--env ROS_LOCALHOST_ONLY=1 --env RMW_IMPLEMENTATION=rmw_cyclonedds_cpp)
fi
exec "${runner[@]}" docker run "${args[@]}" "${terminal[@]}" "${network[@]}" --entrypoint /bin/bash "$image" \
    -ec 'source /opt/ros/jazzy/setup.bash; entry=$1; shift; exec python3 -B "/project/testing/integration/$entry" "$@"' final "$entry" "$mode" "${extra[@]}"
