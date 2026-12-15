#!/usr/bin/env bash
# Inspect the built launch with no network. Physical activation requires a separate supervised session.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
stack=$(realpath -e "${1:?Supply the private directory printed by final_prepare.sh}")
mode=${2:-inspect}
test -r "$stack/install/local_setup.bash" && test -r "$stack/nav2.yaml" || exit 2
net=(--network none)
args=(--show-args)
case "$mode" in
    inspect) ;;
    navigation)
        course_image=$(python3 -B "$here/robot_profile.py" course)
        [[ -t 0 ]] || { echo 'Physical launch requires a supervised terminal.' >&2; exit 2; }
        echo 'Activates mapping, collision monitoring and Nav2 on the live graph. Requires commissioned guarded chassis, local stop, dedicated supervision and approval for this specific activation.'
        read -r -p 'Enter SUPERVISED NAVIGATION START to continue: ' approval
        [[ "$approval" == 'SUPERVISED NAVIGATION START' ]] || exit 2
        net=(--network host -it); args=() ;;
    *) exit 2 ;;
esac
export ROS_DOMAIN_ID=${LIMO_COURSE_DOMAIN:-93}
[[ "$ROS_DOMAIN_ID" != 16 ]] || { echo 'Domain 16 hosts the Foxy dashboard. Use the Jazzy course domain.' >&2; exit 2; }
# The navigation image supplies the servers. Add the middleware from the pinned camera
# image in a private read-only overlay so their processes can receive the course scanner.
cyclone=$(mktemp -d)
trap 'rm -rf -- "$cyclone"' EXIT
camera_image=sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401
docker run --rm --pull never --runtime runc --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" --entrypoint /bin/bash "$camera_image" -ec '
      cd /opt/ros/jazzy
      tar -cf - lib/librmw_cyclonedds_cpp.so lib/aarch64-linux-gnu/{libddsc.so*,libiceoryx*.so} \
        share/ament_index/resource_index/*/rmw_cyclonedds_cpp' | tar -xf - -C "$cyclone"
if [[ $mode == inspect ]]; then
    image=$(python3 -B "$here/robot_profile.py" offline-image)
else
    image=$course_image
fi
docker run --rm --init --pull never --runtime runc "${net[@]}" --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" --pids-limit 380 --cpus 3 --memory 2g \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=160m --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog \
    --env ROS_DOMAIN_ID --env ROS_LOCALHOST_ONLY=1 --env RMW_IMPLEMENTATION=rmw_cyclonedds_cpp --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,src=$stack,dst=/course,readonly" \
    --mount "type=bind,src=$cyclone,dst=/cyclone,readonly" \
    --mount "type=bind,src=$here/final_navigation.launch.py,dst=/final_navigation.launch.py,readonly" \
    --mount "type=bind,src=$here/speed_gate.py,dst=/speed_gate.py,readonly" \
    --mount "type=bind,src=$here/chassis_nodes.py,dst=/chassis_nodes.py,readonly" \
    --entrypoint /bin/bash "$image" \
    -ec 'source /opt/ros/jazzy/setup.bash; source /opt/limo_ws/install/local_setup.bash
         source /course/install/local_setup.bash
         export AMENT_PREFIX_PATH=/cyclone:$AMENT_PREFIX_PATH
         export LD_LIBRARY_PATH=/cyclone/lib:/cyclone/lib/aarch64-linux-gnu:$LD_LIBRARY_PATH
         if [[ ${1:-} == --show-args ]]; then
             python3 -c "import rclpy; rclpy.init(); node=rclpy.create_node(\"runtime_check\"); node.destroy_node(); rclpy.shutdown()"
             python3 /chassis_nodes.py
             for spec in nav2_collision_monitor/collision_monitor nav2_controller/controller_server nav2_planner/planner_server nav2_bt_navigator/bt_navigator slam_toolbox/async_slam_toolbox_node; do
                 test -x "/opt/ros/jazzy/lib/$spec"
             done
         fi
         exec ros2 launch /final_navigation.launch.py "$@"' final "${args[@]}"
