#!/usr/bin/env python3
"""Closed-loop trials on the simulated course, several scenes with one running policy server.

Uses the live bridge's own classes (code/vla_drive: policy client, governor, route check), so what is
tested is the code that would drive the robot. Started by run_trials.py inside the tool container.

    sim_trials.py <scenes.json> <out dir> <config label>

A trial ends when the bridge ends it (policy stopped, LiDAR stop, time limit, a hold that lasts) or at
the first contact. The result is then read from the referee, never from the policy:
  stop        standing within radius_m of the named object
  wrong_stop  standing within radius_m of another object only
  collision   the robot body touched anything (whatever else happened)
  timeout     standing near no object: it did not arrive, and it does not move again
An intervention is an episode in which the safety layer stopped the robot against the policy's wish
anywhere but at the named object: the governor's LiDAR stop, or the collision monitor zeroing a
forward command for at least 0.3 s. The normal LiDAR stop at the target is not counted.
"""
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'code' / 'vla_drive'))
from sim_tools import Course, require_simulation  # noqa: E402
import vla_node  # noqa: E402


class SafetyWatch:
    """Counts the episodes in which the collision monitor holds back a forward command."""

    def __init__(self, node):
        from geometry_msgs.msg import Twist
        self.asked = self.allowed = 0.0
        self.asked_t = 0.0
        self.ticks, self.episodes, self.slowed = 0, [], 0
        node.create_subscription(Twist, '/cmd_vel_mux', self.on_asked, 10)
        node.create_subscription(Twist, '/cmd_vel', self.on_allowed, 10)

    def on_asked(self, msg):
        self.asked, self.asked_t = msg.linear.x, time.monotonic()

    def on_allowed(self, msg):
        self.allowed = msg.linear.x

    def tick(self, at_target):
        live = time.monotonic() - self.asked_t < 0.3 and self.asked > 0.005
        self.slowed += live and 0 < self.allowed < 0.9 * self.asked
        if live and self.allowed == 0.0:
            self.ticks += 1
            if self.ticks == 3:
                self.episodes.append(dict(source='collision_monitor', at_target=at_target))
        else:
            self.ticks = 0


def run(scene, out, label):
    import rclpy
    import rclpy.parameter
    args = vla_node.parse(['--prompt', scene['prompt'], '--socket', '/sock/policy.sock', '--trial-id', scene['id'],
                           '--out', str(out), '--config-label', label, '--image-topic',
                           '/camera/color/image_raw/compressed', '--budget-s', str(scene['time_limit_s']),
                           '--turn-check', 'arc', '--sim-time', '--drive'])
    node = rclpy.create_node('vla_drive', parameter_overrides=[rclpy.parameter.Parameter('use_sim_time', value=True)])
    course, bridge, watch = Course(node), vla_node.Bridge(node, args), SafetyWatch(node)
    try:
        course.place(scene)
        deadline = time.monotonic() + 15.0
        problems = ['not checked']
        while problems and time.monotonic() < deadline:
            vla_node.spin_for(node, 0.5)
            problems = bridge.route_problems()
            if bridge.image is None or bridge.scan is None:
                problems.append('no camera or scan')
        probe = bridge.client.query(bridge.image, scene['prompt']) if bridge.image else {'error': 'no image'}
        if 'error' in probe:
            problems.append('policy server: ' + probe['error'])
        if problems:
            raise RuntimeError('; '.join(problems))
        bridge.arm()
        vla_node.spin_for(node, 0.5)
        target, radius = scene['target'], scene['radius_m']
        t0, wall0, outcome, path = course.state['t'], time.monotonic(), None, []
        next_tick = time.monotonic()
        while outcome is None:
            vla_node.spin_for(node, max(0.0, next_tick - time.monotonic()))
            next_tick = max(next_tick + vla_node.PERIOD_S, time.monotonic())
            decision = bridge.tick()
            s = course.state
            watch.tick(s['distance'].get(target, 99.0) <= radius)
            path.append([round(s['t'] - t0, 2), *s['robot'], round(decision['v'], 4), round(decision['w'], 4)])
            if s['contact']:
                outcome = 'contact'
            elif decision['decision'] == 'end':
                outcome = decision['reason']
        elapsed, wall = course.state['t'] - t0, time.monotonic() - wall0
        for _ in range(30):      # stand still, then look where it stands
            bridge.publish(0.0, 0.0)
            vla_node.spin_for(node, 0.05)
        s = course.state
        near = {k: v for k, v in s['distance'].items() if v <= radius}
        if s['contact']:
            reason = 'collision'
        elif target in near:
            reason = 'stop'
        elif near:
            reason = 'wrong_stop'
        else:
            reason = 'timeout'
        episodes = watch.episodes + ([dict(source='governor', at_target=target in near)] if outcome == 'lidar_stop' else [])
        summary = vla_node.summarize(bridge.log, args, outcome, bridge.reply, True)
        record = dict(scene=scene, config=label, end_reason=reason, bridge_outcome=outcome, elapsed_s=round(elapsed, 2),
                      real_time_factor=round(elapsed / wall, 3), first_object=s['first_within'] or 'NONE',
                      collision=bool(s['contact']), contact=s['contact'], travelled_m=s['travelled_m'],
                      final_distance=s['distance'], final_pose=s['robot'], safety_episodes=episodes,
                      interventions=sum(not e['at_target'] for e in episodes), slowed_ticks=int(watch.slowed),
                      gpu_peak_mb=bridge.reply.get('gpu_peak_mb'), bridge=summary,
                      infer_ms=[round(r['infer_ms'], 2) for r in bridge.log if r.get('infer_ms')],
                      round_trip_ms=[round(r['round_trip_ms'], 2) for r in bridge.log if r.get('round_trip_ms')],
                      path=path)
        return record
    finally:
        bridge.client.close()
        node.destroy_node()


def main(scenes_file, out, label):
    import rclpy
    require_simulation()
    rclpy.init()
    out = Path(out)
    for scene in json.loads(Path(scenes_file).read_text()):
        result = out / f"{scene['id']}.{label}.json"
        if result.exists():
            continue
        for attempt in range(1, 4):
            try:
                record = run(scene, out, label)
                break
            except RuntimeError as exc:     # could not start: nothing was driven, so it is not a result
                print(f"{scene['id']} {label}: not started ({exc})", flush=True)
                time.sleep(2)
        else:
            return 1
        if 'policy_unavailable' in str(record['bridge_outcome']):
            print(f"{scene['id']} {label}: the policy server went away; not recorded", flush=True)
            return 1
        record['start_attempts'] = attempt
        result.write_text(json.dumps(record) + '\n')
        print(f"{scene['id']:18s} {label:16s} {record['end_reason']:10s} first={record['first_object']:10s} "
              f"want={scene['target']:10s} {record['elapsed_s']:5.1f} s {record['travelled_m']:.2f} m "
              f"({record['bridge_outcome']}) rtf {record['real_time_factor']}", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:4]))
