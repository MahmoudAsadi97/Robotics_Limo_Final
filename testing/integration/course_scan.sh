#!/usr/bin/env bash
# Publish /scan on the private Jazzy loopback graph using only the verified Tmini serial device.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
here="$root/testing/integration"
exp="$root/PROJECT_RECOVERY/experiments"
mode=${1:-inspect}
grid=fixed
if [[ $# == 2 && $mode == scan-check && $2 == --variable-grid ]]; then
    grid=variable
    set -- scan-check
fi
seconds=${LIMO_SENSOR_SECONDS:-120}
[[ $# -le 1 && ( "$mode" == run || "$mode" == hallway || "$mode" == inspect || "$mode" == hallway-check || "$mode" == scan-check ) ]] || { echo 'Usage: course_scan.sh [run|inspect|hallway|hallway-check|scan-check]' >&2; exit 2; }
[[ "$seconds" =~ ^[1-9][0-9]{0,2}$ ]] && ((seconds >= 20 && seconds <= 600)) || { echo 'LIMO_SENSOR_SECONDS must be an integer from 20 to 600.' >&2; exit 2; }
profile=$(mktemp)
container_id=''
cleanup() {
    if [[ -n "$container_id" ]] && docker container inspect "$container_id" >/dev/null 2>&1; then
        docker stop --time 3 "$container_id" >/dev/null 2>&1 || true
        docker rm -f "$container_id" >/dev/null 2>&1 || true
    fi
    rm -f -- "$profile"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

python3 - "$exp/EXP_SCAN_WIDTH_023/fixture.json" "$profile" "$mode" "$grid" <<'PY'
import hashlib, json, sys, yaml
from pathlib import Path
src, target = map(Path, sys.argv[1:3])
mode, grid = sys.argv[3:]
raw = src.read_bytes()
if hashlib.sha256(raw).hexdigest() != '919de7c93b15676af0ca92ed3d224c7f214216159f37649dd63213f0773e4683':
    raise ValueError('Unexpected scanner fixture identity')
cfg = json.loads(raw)['config']['effective_parameters']
if mode == 'scan-check':
    cfg['fixed_resolution'] = grid == 'fixed'
    print(json.dumps(dict(event='scan_profile', parameters=cfg)), flush=True)
target.write_text(yaml.safe_dump({'/ydlidar_ros2_driver_node': {'ros__parameters': cfg}}))
PY

net=(--network none --env ROS_DOMAIN_ID=97)
device=()
domain=93
if [[ "$mode" == hallway || "$mode" == hallway-check || "$mode" == scan-check ]]; then
    domain=94
    [[ "$mode" == hallway-check ]] && mode=inspect
fi
if [[ "$mode" != inspect ]]; then
    [[ $(id -u) != 0 ]]
    if [[ $domain == 94 ]]; then
        python3 -B "$here/robot_profile.py" hallway >/dev/null
    else
        python3 -B "$here/robot_profile.py" course >/dev/null
        [[ ${ROS_DOMAIN_ID:-16} == 16 ]]
    fi
    tty=$(python3 -B - "$exp/EXP_SCAN_007/host_precheck.py" <<'PY'
import runpy, sys
from pathlib import Path
helpers = runpy.run_path(sys.argv[1])
alias = Path('/dev/ydlidar')
s = helpers['scanner_identity'](alias)
identity = (s['usb_port'], s['driver'], s['usb_vid'], s['usb_pid'])
if not alias.is_symlink() or identity != ('1-2.4', 'cp210x', '10c4', 'ea60'):
    raise ValueError('Unexpected scanner identity or USB port')
targets = [Path(s[key]) for key in ('tty', 'usb_node')]
owners = helpers['command']('fuser', *map(str,targets), expected=(0,1))
if owners.returncode != 1 or owners.stdout.strip() or owners.stderr.strip() or helpers['conflicting_containers'](targets):
    raise RuntimeError('Scanner already reserved or owned')
print(targets[0])
PY
)
    net=(--network host --env ROS_DOMAIN_ID=$domain --env ROS_LOCALHOST_ONLY=1 --env FASTDDS_BUILTIN_TRANSPORTS=UDPv4)
    device=(--device="$tty:/dev/ydlidar:rw" --group-add "$(stat -Lc %g "$tty")")
fi

image=sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa
if [[ $domain == 94 ]]; then
    image=sha256:02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb
fi
if [[ $mode == scan-check ]]; then
    seconds=30
    net=(--network none --env ROS_DOMAIN_ID=94
        --mount "type=bind,src=$here/scan_measure.py,dst=/project/testing/integration/scan_measure.py,readonly"
        --mount "type=bind,src=$here/course_clearance.py,dst=/project/testing/integration/course_clearance.py,readonly"
        --mount "type=bind,src=$root/testing/replay/replay_gate.py,dst=/project/testing/replay/replay_gate.py,readonly"
        --mount "type=bind,src=$root/PROJECT_RECOVERY/config/safety.example.json,dst=/project/PROJECT_RECOVERY/config/safety.example.json,readonly")
fi
if [[ -n ${LIMO_PROJECT:-} && $mode == hallway ]]; then
    export LIMO_SCANNER="$tty" LIMO_SCAN_GID=$(stat -Lc %g "$tty") LIMO_SCAN_CONFIG="$profile"
    container_id="$LIMO_PROJECT-lidar"
    bash "$here/compose_service.sh" lidar "$container_id" -s INT -k 2 "$seconds" /bin/bash -ec '
        source /opt/ros/jazzy/setup.bash
        source /opt/limo_ws/install/local_setup.bash
        executable=/opt/limo_ws/install/lib/ydlidar_ros2_driver/ydlidar_ros2_driver_node
        echo "12e5deeb169b997b7ce0f2dbd46f61c43d4171a0b91d3b47e6be3d16a34ce509  $executable" | sha256sum --check --status
        exec "$executable" --ros-args -r __ns:=/ -r __node:=ydlidar_ros2_driver_node --params-file /scan.yaml' &
    wait "$!"
    exit
fi
container_id=$(docker create --init --rm --pull never --runtime runc "${net[@]}" "${device[@]}" \
    --ipc private --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" --pids-limit 128 --cpus 2 --memory 700m \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=96m --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog \
    --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$profile,dst=/scan.yaml,readonly" \
    --entrypoint /usr/bin/timeout "$image" --signal=INT --kill-after=2s "$seconds" /bin/bash -ec '
        source /opt/ros/jazzy/setup.bash
        source /opt/limo_ws/install/local_setup.bash
        executable=/opt/limo_ws/install/lib/ydlidar_ros2_driver/ydlidar_ros2_driver_node
        echo "12e5deeb169b997b7ce0f2dbd46f61c43d4171a0b91d3b47e6be3d16a34ce509  $executable" | sha256sum --check --status
        if [[ $1 == scan-check ]]; then
            test ! -e /dev/ttyTHS0 && test -c /dev/ydlidar || exit 2
            exec python3 -Bu /project/testing/integration/scan_measure.py "$executable"
        fi
        if [[ $1 == inspect ]]; then
            test ! -e /dev/ydlidar
            exec python3 -c "
import json, rclpy, yaml
expected=yaml.safe_load(open(\"/scan.yaml\"))[\"/ydlidar_ros2_driver_node\"][\"ros__parameters\"]
rclpy.init(args=[\"--ros-args\",\"--params-file\",\"/scan.yaml\"])
node=rclpy.create_node(\"ydlidar_ros2_driver_node\",automatically_declare_parameters_from_overrides=True)
assert all(node.get_parameter(k).value == v for k,v in expected.items())
print(json.dumps(dict(profile_verified=True, scanner_mapped=False, node=node.get_fully_qualified_name(),parameters=expected)))
node.destroy_node()
rclpy.shutdown()"
        fi
        exec "$executable" --ros-args -r __ns:=/ -r __node:=ydlidar_ros2_driver_node --params-file /scan.yaml
    ' course-scan "$mode")
docker start --attach "$container_id" &
attach_pid=$!
wait "$attach_pid"
