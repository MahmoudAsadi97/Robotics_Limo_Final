#!/usr/bin/env bash
# Record ONE teleoperated demonstration as MCAP and add its row to the trajectory index.
# Runs `ros2 bag record -s mcap` in the local Jazzy image (the host's Foxy has no MCAP plugin).
# It subscribes only, plus it publishes the instruction text on $INSTRUCTION_TOPIC; it never
# publishes velocity. Drive the robot with the teleop source while it records; Ctrl+C stops.
#
#   DEMOS=~/demos ROS_DOMAIN_ID=16 bash code/demonstrations/record_demo.sh d01 bottle-A \
#       "go to the bottle in front and stop"
#
# Optional: RGB_TOPIC, ACTION_TOPIC (teleop request = the label), GUARDED_TOPIC, ODOM_TOPIC,
# SCAN_TOPIC, INSTRUCTION_TOPIC, MAX_SECONDS (60), LOCAL_ROS_IMAGE (ros2-jazzy-limo:20260929),
# USE_SIM_TIME=1 (stamp the recording with /clock; simulation only), LIMO_STACK (limo-nav | host). Joins the stack's DDS graph the same way as code/run_in_stack.sh.
set -euo pipefail
if [ "$#" -ne 3 ]; then
    echo 'usage: record_demo.sh <trajectory_id> <group_id> "<instruction>"' >&2; exit 2
fi
id=$1 group=$2 instruction=$3
: "${DEMOS:?directory that holds index.csv and the recordings}" "${ROS_DOMAIN_ID:?}"
case "$id$group" in *[!A-Za-z0-9_.-]*) echo 'ids: letters, digits, _ . - only' >&2; exit 2;; esac
case "$instruction" in *[\"\'\\]*) echo 'instruction must not contain quotes or backslashes' >&2; exit 2;; esac
RGB_TOPIC=${RGB_TOPIC:-/camera/color/image_raw/compressed}
ACTION_TOPIC=${ACTION_TOPIC:-/nav/teleop_cmd_vel}
GUARDED_TOPIC=${GUARDED_TOPIC:-/cmd_vel}   # limo-nav: collision monitor output; classroom: /cmd_vel_safe
ODOM_TOPIC=${ODOM_TOPIC:-/odom}
SCAN_TOPIC=${SCAN_TOPIC:-/scan}
INSTRUCTION_TOPIC=${INSTRUCTION_TOPIC:-/instruction}
MAX_SECONDS=${MAX_SECONDS:-60}
IMAGE=${LOCAL_ROS_IMAGE:-ros2-jazzy-limo:20260929}
mkdir -p "$DEMOS"
demos=$(cd "$DEMOS" && pwd -P)
if [ -e "$demos/$id" ]; then echo "$demos/$id exists; choose a new trajectory id" >&2; exit 2; fi
index="$demos/index.csv"
[ -f "$index" ] || echo 'trajectory_id,group_id,bag,instruction' > "$index"
if cut -d, -f1 "$index" | grep -qx "$id"; then echo "$id already in $index" >&2; exit 2; fi

echo "Recording $id (group $group): \"$instruction\" for at most ${MAX_SECONDS}s. Drive with teleop; Ctrl+C to stop."
source "$(dirname "$0")/../stack_net.sh"
docker run --rm --init --pull=never "${ros_net[@]}" \
    --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges \
    --env HOME=/tmp --env ROS_LOG_DIR=/tmp/roslog --env USE_SIM_TIME="${USE_SIM_TIME:-}" \
    --volume "$demos:/demos:rw" --entrypoint bash "$IMAGE" -c '
source /opt/ros/jazzy/setup.bash
ros2 topic pub -r 2 "$1" std_msgs/msg/String "{data: \"$2\"}" > /dev/null &
pub=$!
sleep 1
timeout -s INT "$3" ros2 bag record ${USE_SIM_TIME:+--use-sim-time} -s mcap -o "/demos/$4" "$1" "${@:5}" &
rec=$!
trap "kill -INT $rec 2>/dev/null" INT TERM
wait $rec || true
wait $rec 2>/dev/null || true
kill $pub 2>/dev/null || true' record "$INSTRUCTION_TOPIC" "$instruction" "$MAX_SECONDS" "$id" \
    "$RGB_TOPIC" "$ACTION_TOPIC" "$GUARDED_TOPIC" "$ODOM_TOPIC" "$SCAN_TOPIC"

bag=$(cd "$demos" && ls "$id"/*.mcap 2>/dev/null | head -1)
if [ -z "$bag" ]; then echo "no MCAP written for $id" >&2; exit 1; fi
# Every stream the converter needs must be present; the others are context for review.
python3 - "$demos/$id/metadata.yaml" "$RGB_TOPIC" "$ACTION_TOPIC" "$INSTRUCTION_TOPIC" "$GUARDED_TOPIC" "$ODOM_TOPIC" "$SCAN_TOPIC" <<'EOF2'
import sys, yaml
info = yaml.safe_load(open(sys.argv[1]))['rosbag2_bagfile_information']
counts = {t['topic_metadata']['name']: t['message_count'] for t in info['topics_with_message_count']}
print('duration %.1f s' % (info['duration']['nanoseconds'] / 1e9))
for topic in sys.argv[2:]:
    print('  %-40s %6d messages' % (topic, counts.get(topic, 0)))
missing = [t for t in sys.argv[2:5] if not counts.get(t)]
if missing:
    sys.exit('NOT ADDED to the index: no messages on ' + ', '.join(missing))
EOF2
echo "$id,$group,$bag,$instruction" >> "$index"
echo "saved $demos/$bag and added it to $index"
