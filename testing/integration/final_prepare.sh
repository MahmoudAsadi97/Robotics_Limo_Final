#!/usr/bin/env bash
# Build the classroom overlay in a new private directory. No chassis devices or live ROS network.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../.." && pwd -P)
stack=$(mktemp -d "$HOME/limo-final-stack.XXXXXXXX")
mkdir "$stack/src"
echo "Private build directory $stack"
source_repo=${LIMO_SOURCE_REPO:-/home/student/limo_nav}
for item in 'limo_mapping 94bd510799fc8610829c3c3d4b08ca261a932267' 'limo_nav2 fc7daa6ce84b959bc97489f7fb3bd514d49f907d' 'limo_safety 31eccddbd87135e599020cf522773e7e8b20f2d9'; do
    read -r pkg rev <<< "$item"
    if ! git -C "$source_repo" cat-file -e "$rev^{commit}" 2>/dev/null; then
        source_repo="$stack/project-source"
        [[ -d "$source_repo" ]] || git init -q "$source_repo"
        git -C "$source_repo" fetch -q --depth=1 https://github.com/mahmoud-oscar-tofa/limo_nav.git "$rev"
    fi
    git -C "$source_repo" archive "$rev" "source/$pkg" | tar -xf - --strip-components=1 -C "$stack/src"
done
for item in 'twist_mux 4.4.0 20e8f21b24ae6f49dc5a8d4d40b537c102f767dc' 'twist_mux_msgs 3.0.1 947db06f79dd6ea2447f5edea3b618bbae1953dd'; do
    read -r pkg tag rev <<< "$item"
    git -c advice.detachedHead=false clone -q --depth=1 -b "$tag" "https://github.com/ros-teleop/$pkg.git" "$stack/src/$pkg"
    [[ $(git -C "$stack/src/$pkg" rev-parse HEAD) == "$rev" ]]
done
image=$(python3 -B "$here/robot_profile.py" offline-image)
echo "Build image $image"
docker run --rm --init --pull never --runtime runc --network none --ipc private --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" --pids-limit 180 --memory 2g --cpus 2 \
    --tmpfs /tmp:rw,nosuid,nodev,size=160m --env HOME=/tmp --env CMAKE_BUILD_PARALLEL_LEVEL=1 \
    --mount "type=bind,src=$stack,dst=/course" --workdir /course \
    --mount "type=bind,src=$root/PROJECT_RECOVERY/experiments/EXP_ROUTE_020/orderly-shutdown.patch,dst=/base.patch,readonly" \
    --entrypoint /bin/bash "$image" -ec '
      source /opt/ros/jazzy/setup.bash
      source /opt/limo_ws/install/local_setup.bash
      cp -r /opt/limo_ws/src/limo_ros2/limo_base src/
      patch --fuzz=0 -p1 -d src/limo_base </base.patch
      colcon build --executor sequential --cmake-args -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release
      source install/local_setup.bash
      for p in limo_mapping limo_nav2 limo_safety limo_base twist_mux twist_mux_msgs; do
          test "$(ros2 pkg prefix "$p")" = "/course/install/$p"
      done
      ros2 pkg executables limo_base
      ros2 pkg executables twist_mux'
python3 -B "$here/final_params.py" "$stack"
printf 'Prepared overlay at %s (container mount point /course).\n' "$stack"
