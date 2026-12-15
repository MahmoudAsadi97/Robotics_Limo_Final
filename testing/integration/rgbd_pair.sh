#!/usr/bin/env bash
# One software-registered 640x480 pair. Only the two Dabai USB functions are mapped.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
devices=()
for spec in '1-3.2 0557' '1-3.4 0657'; do
    read -r port product <<< "$spec"
    node="/sys/bus/usb/devices/$port"
    [[ $(<"$node/idVendor") == 2bc5 && $(<"$node/idProduct") == "$product" ]]
    printf -v usb '/dev/bus/usb/%03d/%03d' "$(<"$node/busnum")" "$(<"$node/devnum")"
    devices+=(--device="$usb:$usb:rw")
done
for node in /dev/video0 /dev/video1; do
    [[ $(<"/sys/class/video4linux/${node##*/}/name") == 'Dabai DC1: Dabai DC1' ]]
    devices+=(--device="$node:$node:rw")
done
exec docker run --rm --init --pull never --runtime runc --network none --ipc private --read-only \
    --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" --group-add "$(stat -c %g /dev/video0)" \
    --cpus 2 --pids-limit 128 --memory 1g --ulimit core=0 --tmpfs /tmp:rw,exec,nosuid,nodev,size=64m \
    --env HOME=/tmp --workdir /tmp "${devices[@]}" --mount "type=bind,src=$here/rgbd_pair.cpp,dst=/pair.cpp,readonly" \
    --entrypoint /usr/bin/timeout sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401 \
    -k 2 25 /bin/bash -ec 'p=/opt/limo_ws/src/OrbbecSDK_ROS2/orbbec_camera/SDK
    g++ -std=c++14 /pair.cpp -I"$p/include" -L"$p/lib/arm64" -Wl,-rpath,"$p/lib/arm64" -lOrbbecSDK -o /tmp/capture
    exec /tmp/capture'
