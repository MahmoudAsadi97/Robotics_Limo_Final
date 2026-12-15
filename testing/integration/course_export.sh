# Jazzy loopback relay. Domain 94 is reserved for the stationary viewer.
# The Jazzy subscriber shares only domain 93 over loopback with the two sensor drivers.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
domain=93
mode=bridge
case ${2:-} in
    hallway) domain=94; mode=hallway ;;
    observe) mode=observe ;;
    search) mode=search ;;
    '') ;;
    *) exit 2 ;;
esac
[[ $# == 1 || $# == 2 ]] || { echo 'Usage: course_export.sh <private relay directory>' >&2; exit 2; }
relay=$(realpath -e -- "$1")
[[ -d "$relay" && $(stat -c '%u:%a' "$relay") == "$(id -u):700" ]] || { echo 'Expected private operator-owned relay directory.' >&2; exit 2; }
seconds=${LIMO_SENSOR_SECONDS:-120}
[[ "$seconds" =~ ^[1-9][0-9]{0,2}$ ]] && ((seconds >= 20 && seconds <= 600)) || exit 2
state=$(mktemp -d)
container="limo-sensor-export-${state##*.}"
cleanup() {
    local rc=$?
    trap - EXIT INT TERM HUP
    if docker container inspect "$container" >/dev/null 2>&1; then
        docker stop --time 3 "$container" >/dev/null || rc=1
        docker rm -f "$container" >/dev/null 2>&1 || true
    fi
    rmdir "$state"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
# CycloneDDS receives the FastDDS scanner across private IPC namespaces.
image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
if [[ -n ${LIMO_PROJECT:-} && $mode == hallway ]]; then
    export LIMO_RELAY="$relay"
    bash "$here/compose_service.sh" relay "$container" -s INT -k 2 "$seconds" /bin/bash -ec \
      'source /opt/ros/jazzy/setup.bash; exec python3 -B /export.py' &
    wait "$!"
    exit
fi
docker create --name "$container" --init --rm --pull never --runtime runc --network host --ipc private \
    --read-only --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --cpus 2 --pids-limit 128 --memory 500m --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m \
    --env ROS_DOMAIN_ID=$domain --env LIMO_EXPORT_MODE=$mode --env ROS_LOCALHOST_ONLY=1 --env RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
    --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$relay,dst=/io,readonly" \
    --mount "type=bind,src=$here/course_export.py,dst=/export.py,readonly" \
    --mount "type=bind,src=$here/course_telemetry.py,dst=/course_telemetry.py,readonly" \
    --entrypoint /usr/bin/timeout "$image" -s INT -k 2 "$seconds" /bin/bash -ec \
    'source /opt/ros/jazzy/setup.bash; exec python3 -B /export.py' >/dev/null
docker start --attach "$container" &
wait "$!"
