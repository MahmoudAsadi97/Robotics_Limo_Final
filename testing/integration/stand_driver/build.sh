#!/usr/bin/env bash
# Compile only. No robot devices, no network and no modification of the overlay.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
src=/home/student/limo-map-params.JROG26XV/src/limo_base
image=sha256:02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb
out=$(mktemp -d /home/student/limo-stand.XXXXXXXX)
echo "Build directory $out"
mkdir "$out/src"
files=(CMakeLists.txt package.xml include/limo_base/{limo_driver,limo_protocol,serial_port}.h
       src/{limo_base_node,limo_driver,serial_port}.cpp)
(cd "$src" && cp --parents -- "${files[@]}" "$out/src")
cd "$out/src"
sha256sum "${files[@]}" > ../sources.sha256
[[ $(sha256sum ../sources.sha256 | cut -d' ' -f1) = 4c56324ab0cfc296c07ee99b241085033f6a7635f2c832420c08df2bdb15ec4e ]] ||
    { echo 'Unexpected base driver source' >&2; exit 1; }
cp -- "$here/stand.patch" ../stand.patch
patch --batch --forward --fuzz=0 -p1 < ../stand.patch
cd "$out"
docker run --rm --init --pull never --runtime runc --network none --ipc private --read-only \
    --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --pids-limit 120 --memory 2g --cpus 2 --tmpfs /tmp:rw,nosuid,nodev,size=160m \
    --env HOME=/tmp --mount "type=bind,src=$out,dst=/stand" --workdir /stand \
    --entrypoint /bin/bash "$image" -ec '
      source /opt/ros/jazzy/setup.bash
      source /opt/limo_ws/install/local_setup.bash
      cmake -S src -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_STANDARD=17 -DBUILD_TESTING=OFF
      cmake --build build --parallel 1 --target limo_stand_base
      cp build/limo_stand_base ./limo_stand_base' 2>&1 | tee build.log
sha256sum stand.patch limo_stand_base | tee hashes.sha256
printf 'Stand-only binary %s/limo_stand_base\n' "$out"

