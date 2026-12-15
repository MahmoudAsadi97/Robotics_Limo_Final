#!/usr/bin/env bash
# Linux inventory. Only metadata and package names are queried. Supply a NEW directory.
set -eu
umask 077
if [[ $# -ne 1 ]]; then echo "Usage: inspect_environment.sh NEW_DIRECTORY" >&2; exit 2; fi
repo=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
mkdir -- "$1"
out=$(cd -- "$1" && pwd -P)
py=${LIMO_PYTHON:-python3}
"$py" "$repo/code/edge_deploy/preflight.py" > "$out/host.json"

query() {
    local rc=0
    printf '\n$ '; printf '%q ' "$@"; printf '\n'
    "$@" || rc=$?
    printf '[exit %d]\n' "$rc"
}
{
    query uname -srm
    query git -C "$repo" rev-parse HEAD
    query git -C "$repo" branch --show-current
    query lscpu
    query df -B1 "$repo"
    query lsusb -t
    shopt -s nullglob
    for device in /sys/class/video4linux/video*; do
        printf '%s\n' "$device"
        query cat "$device/name"
        query readlink -f "$device/device/driver"
    done
    for device in /dev/ydlidar /dev/ttyUSB* /dev/ttyACM*; do
        if [[ -e "$device" ]]; then query readlink -f "$device"; fi
    done
    for rule in /etc/udev/rules.d/*ydlidar* /etc/udev/rules.d/*orbbec*; do
        printf 'udev %s\n' "$rule"
    done
    for file in /etc/limo/robot.env /etc/limo-jazzy/limo-jazzy.env; do
        if [[ -r "$file" ]]; then
            printf '%s\n' "$file"
            query grep -E '^(ROBOT_NAME|ROS_DOMAIN_ID|LIMO_COMPONENTS)=' "$file"
        fi
    done
    for prefix in /opt/ros/*; do printf 'ROS installation %s\n' "$prefix"; done
    for file in /usr/local/cuda/bin/nvcc /usr/src/tensorrt/bin/trtexec; do
        if [[ -x "$file" ]]; then printf 'installed executable %s\n' "$file"; fi
    done
    query dpkg-query -W '-f=${db:Status-Status} ${Package} ${Version}\n' python3-opencv python3-pil python3-numpy python3-yaml python3-libnvinfer python3-venv python3.8-venv libopenblas-dev
    query docker version --format '{{.Server.Version}}'
    query docker info --format '{{.DefaultRuntime}} {{range $k,$v := .Runtimes}}{{$k}} {{end}}'
    query docker container ls -a --format '{{.ID}} {{.Names}} {{.Image}} {{.Status}}'
    query docker image ls --no-trunc --digests --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Digest}} {{.Size}}'
    query systemctl list-units --all 'limo*' 'ydlidar*' --no-legend --no-pager
    query systemctl list-unit-files 'limo*' --no-legend --no-pager
    query ss -lunH '( sport = :11811 )'
} > "$out/platform.txt" 2>&1
