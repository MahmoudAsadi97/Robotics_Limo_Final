#!/usr/bin/env bash
set -eo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
source /opt/ros/foxy/setup.bash
if [[ -z "${ROS_DOMAIN_ID:-}" && -r /etc/limo/robot.env ]]; then
    export ROS_DOMAIN_ID=$(awk -F= '$1=="ROS_DOMAIN_ID"{print $2; exit}' /etc/limo/robot.env)
fi
exec /usr/bin/python3 -B "$here/live_view.py" "$@"
