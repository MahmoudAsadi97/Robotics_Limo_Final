#!/usr/bin/env bash
# Runs inside the simulation container (started by run_sim.sh): Gazebo, the simulated drivers and the
# lab stack's own safety layer (limo_safety: twist_mux -> collision monitor -> /cmd_vel).
set +u
source /opt/ros/jazzy/setup.bash
source /opt/limo/ws/install/setup.bash
unset GZ_IP
if [ -n "${SIM_GPU_LIBS:-}" ]; then export LD_LIBRARY_PATH=$SIM_GPU_LIBS:${LD_LIBRARY_PATH:-}; unset LIBGL_ALWAYS_SOFTWARE; fi
export GZ_PARTITION=limo_nav_sim GZ_SIM_RESOURCE_PATH=/sim/models HOME=/tmp ROS_LOG_DIR=/tmp/roslog
trap 'kill 0' EXIT INT TERM
gz sim -s -r --headless-rendering "/sim/worlds/${SIM_WORLD:-approach_arena.sdf}" &
sim=("--ros-args" "-p" "use_sim_time:=true")
# The bridge is the simulated chassis driver: it is the /cmd_vel subscriber and the /odom publisher,
# under the name the real driver has.
ros2 run ros_gz_bridge parameter_bridge --ros-args -r __node:=limo_base -p config_file:=/sim/bridge.yaml \
    -p use_sim_time:=true -p qos_overrides./tf.publisher.depth:=50 &
tf() { ros2 run tf2_ros static_transform_publisher --x "$1" --y "$2" --z "$3" --frame-id "$4" --child-frame-id "$5" "${sim[@]}" & }
tf 0 0 0 base_footprint base_link
tf 0.105 0 0.11 base_link laser_link
tf 0 0 0 base_link imu_link
tf 0.17 0 0.19 base_footprint camera_link
ros2 run tf2_ros static_transform_publisher --frame-id camera_link --child-frame-id camera_color_optical_frame \
    --qx -0.5 --qy 0.5 --qz -0.5 --qw 0.5 "${sim[@]}" &
python3 -B /sim/sim_camera.py "${sim[@]}" &
python3 -B /sim/sim_referee.py "${sim[@]}" &
ros2 launch limo_safety safety.launch.py use_sim_time:=true &
wait
