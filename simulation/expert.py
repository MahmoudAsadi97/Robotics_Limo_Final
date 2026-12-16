#!/usr/bin/env python3
"""Scripted demonstrator for one simulated scene (stands in for the teleoperating student).

Drives to the target with the referee's true pose, on the teleop input of the stack, so every command
passes twist_mux and the collision monitor exactly as a person's would. Same speed limits as the policy
governor (0.10 m/s, 0.30 rad/s). Stops 0.43 m from the target and then holds zero for 2 s, so that the
demonstration also shows stopping. Waits for a recorder before it moves.

    OUT=dir bash code/run_in_stack.sh simulation/expert.py /out/scene.json /out/result.json
"""
import json
import math
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim_tools import Course, require_simulation  # noqa: E402

TOPIC = '/nav/teleop_cmd_vel'
STOP_M = 0.43


def command(state, target):
    x, y, yaw = state['robot']
    gx, gy, _ = state['objects'][target]
    err = math.atan2(gy - y, gx - x) - yaw
    err = math.atan2(math.sin(err), math.cos(err))
    near = state['distance'].get(target)
    if near is not None and near <= STOP_M:
        return None
    w = max(-0.30, min(0.30, 1.5 * err))
    v = 0.10 * max(0.2, 1.0 - abs(err) / 0.5)
    if near is not None:
        v = min(v, max(0.04, 0.5 * (near - 0.35)))
    return v, w


def main(scene_file, result_file):
    import rclpy
    from geometry_msgs.msg import Twist
    require_simulation()
    scene = json.loads(Path(scene_file).read_text())
    rclpy.init()
    node = rclpy.create_node('sim_expert')
    course, pub = Course(node), node.create_publisher(Twist, TOPIC, 10)

    def send(v, w):
        msg = Twist()
        msg.linear.x, msg.angular.z = float(v), float(w)
        pub.publish(msg)

    course.place(scene)
    deadline = time.monotonic() + 30.0
    while 'rosbag2_recorder' not in [i.node_name for i in node.get_subscriptions_info_by_topic(TOPIC)]:
        if time.monotonic() > deadline:
            raise SystemExit('no recorder on ' + TOPIC)
        course.spin(0.2)
    course.spin(2.5)   # the instruction topic and the first images are in the recording before motion
    t0, wall0, outcome, next_tick = course.state['t'], time.monotonic(), 'timeout', time.monotonic()
    while course.state['t'] - t0 < scene['time_limit_s']:
        if course.state['contact']:
            outcome = 'collision'
            break
        cmd = command(course.state, scene['target'])
        if cmd is None:
            outcome = 'arrived'
            break
        send(*cmd)
        next_tick += 0.05
        course.spin(max(0.002, next_tick - time.monotonic()))
    for _ in range(40):
        send(0.0, 0.0)
        course.spin(0.05)
    s = course.state
    result = dict(id=scene['id'], outcome=outcome, seconds=round(s['t'] - t0, 2),
                  real_time_factor=round((s['t'] - t0) / (time.monotonic() - wall0), 3), contact=s['contact'],
                  first_within=s['first_within'], distance=s['distance'].get(scene['target']),
                  travelled_m=s['travelled_m'])
    # an example worth learning from: reached the named object and touched nothing. The recording is stamped
    # with the simulation clock, so a slow computer does not stretch the labels; below 0.3x the 20 Hz command
    # stream would become too coarse for the 0.2 s label age.
    result['good'] = bool(outcome == 'arrived' and not s['contact'] and s['first_within'] == scene['target']
                          and result['real_time_factor'] >= 0.3)
    Path(result_file).write_text(json.dumps(result) + '\n')
    print(json.dumps(result))
    return 0 if result['good'] else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
