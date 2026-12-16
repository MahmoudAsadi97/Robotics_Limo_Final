#!/usr/bin/env bash
# Start or stop the simulated LM-003367 on its own internal Docker network (no route to the robot's
# network, a private ROS domain). The layout mirrors the real robot: a Fast DDS discovery server and
# containers on an internal network, so the project tools join it exactly as they join the robot:
#
#   bash simulation/run_sim.sh up            # Gazebo (headless), drivers, safety layer
#   source simulation/sim_env.sh             # points code/run_in_stack.sh and record_demo.sh at the sim
#   OUT=~/sim-out bash code/run_in_stack.sh code/motion_check/motion_check.py preflight --out /out
#   bash simulation/run_sim.sh down
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
net=limo_sim_ros subnet=172.31.250 image=${SIM_IMAGE:-limo-nav-sim:harmonic}
env=(--env ROS_DOMAIN_ID=97 --env ROS_DISCOVERY_SERVER=$subnet.2:11811 --env ROS_SUPER_CLIENT=TRUE
     --env FASTDDS_BUILTIN_TRANSPORTS=UDPv4 --env RMW_IMPLEMENTATION=rmw_fastrtps_cpp
     --env GZ_PARTITION=limo_nav_sim)
# Rendering: the Jetson's GPU through the NVIDIA container runtime (real-time), or Mesa software
# rendering with SIM_RENDER=software (about 0.2x real time on the Orin Nano, any machine).
if [ "${SIM_RENDER:-gpu}" = gpu ]; then
  render=(--runtime nvidia --group-add video --env NVIDIA_VISIBLE_DEVICES=all --env NVIDIA_DRIVER_CAPABILITIES=all
          --env SIM_GPU_LIBS=/usr/lib/aarch64-linux-gnu/tegra:/usr/lib/aarch64-linux-gnu/tegra-egl)
else
  render=(--env LIBGL_ALWAYS_SOFTWARE=1)
fi
case "${1:-}" in
  up)
    bash "$here/mem_guard.sh" check
    docker network inspect $net >/dev/null 2>&1 || docker network create --internal --subnet $subnet.0/24 $net >/dev/null
    docker run -d --rm --init --pull=never --name limo_sim_discovery --network $net --ip $subnet.2 \
        --user "$(id -u):$(id -g)" "${env[@]}" --entrypoint bash "$image" \
        -c "source /opt/ros/jazzy/setup.bash; exec fastdds discovery -i 0 -l $subnet.2 -p 11811" >/dev/null
    docker run -d --rm --init --pull=never --name limo_sim --hostname limo-sim --network $net --oom-score-adj 1000 \
        --user "$(id -u):$(id -g)" --cpus "${SIM_CPUS:-4}" --memory "${SIM_MEMORY:-2500m}" "${env[@]}" "${render[@]}" \
        --env SIM_WORLD="${SIM_WORLD:-approach_arena.sdf}" \
        --mount "type=bind,src=$here,dst=/sim,readonly" --entrypoint bash "$image" /sim/sim_entry.sh >/dev/null
    nohup bash "$here/mem_guard.sh" watch >> "${SIM_GUARD_LOG:-$HOME/limo-sim-guard.log}" 2>&1 < /dev/null &
    echo "simulation starting: docker logs -f limo_sim" ;;
  down)
    docker stop -t 3 limo_sim limo_sim_discovery >/dev/null 2>&1 || true
    docker network rm $net >/dev/null 2>&1 || true
    echo "simulation stopped" ;;
  *) echo "usage: run_sim.sh up|down" >&2; exit 2 ;;
esac
