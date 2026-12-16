# Sourced by run_in_stack.sh and demonstrations/record_demo.sh. Sets ros_net: the docker arguments
# that put a tool container on the same DDS graph as the running robot stack.
#
#   LIMO_STACK=limo-nav (default)  ~/limo_nav/source/limo_docker: containers on the internal docker
#       network "ros" with a Fast DDS discovery server (172.31.242.2:11811). Not reachable from the
#       host network. Override LIMO_NETWORK / LIMO_DISCOVERY for a test network.
#   LIMO_STACK=host                host network, localhost-only discovery, CycloneDDS (the repo's
#       own compose.yaml services and the simulated robot in code/motion_check/fixture_robot.py).
: "${ROS_DOMAIN_ID:?set ROS_DOMAIN_ID to the robot stack domain (LM-003367: 16)}"
case "${LIMO_STACK:-limo-nav}" in
  limo-nav)
    net=${LIMO_NETWORK:-$(docker network ls --filter label=com.docker.compose.network=ros \
                          --filter label=com.docker.compose.project=limo_docker --format '{{.Name}}' | head -1)}
    if [ -z "$net" ] || ! docker network inspect "$net" >/dev/null 2>&1; then
      echo "The lab stack is not running (no docker network 'ros' from ~/limo_nav/source/limo_docker)." >&2
      echo "Start it the lab's way (bash setup.sh there), or set LIMO_STACK=host for the host-network stack." >&2
      exit 2
    fi
    if [ "$(docker network inspect -f '{{len .Containers}}' "$net")" = 0 ]; then
      echo "Docker network $net exists but no container is on it: the lab stack is stopped." >&2
      echo "Start it the lab's way (bash setup.sh in ~/limo_nav/source/limo_docker) and retry." >&2
      exit 2
    fi
    # --hostname: the tools confirm and record the robot by its host name, as on the host network
    # (the simulation gets its own name, so a simulated run can never be confirmed as the robot)
    stack_host=$(hostname)
    if [ -n "${LIMO_SIM:-}" ]; then
        if [ "$net" != limo_sim_ros ]; then echo "LIMO_SIM is set but the network is $net, not the simulation" >&2; return 2; fi
        stack_host=limo-sim
    fi
    ros_net=(--network "$net" --ipc private --hostname "$stack_host"
             --env ROS_DOMAIN_ID="$ROS_DOMAIN_ID" --env ROS_DISCOVERY_SERVER="${LIMO_DISCOVERY:-172.31.242.2:11811}"
             --env ROS_SUPER_CLIENT=TRUE --env FASTDDS_BUILTIN_TRANSPORTS=UDPv4
             --env RMW_IMPLEMENTATION=rmw_fastrtps_cpp)
    ;;
  host)
    # Fast DDS delivers no data across private-IPC containers; Cyclone interoperates with it.
    ros_net=(--network host --ipc private
             --env ROS_DOMAIN_ID="$ROS_DOMAIN_ID" --env ROS_LOCALHOST_ONLY="${ROS_LOCALHOST_ONLY:-1}"
             --env FASTDDS_BUILTIN_TRANSPORTS=UDPv4 --env RMW_IMPLEMENTATION="${TOOL_RMW:-rmw_cyclonedds_cpp}")
    ;;
  *) echo "LIMO_STACK must be limo-nav or host" >&2; exit 2 ;;
esac
