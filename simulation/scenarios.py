#!/usr/bin/env python3
"""Seeded scenes for the simulated approach task: one named target, two distractors, a start pose.

    python3 simulation/scenarios.py demos --seed 100 > demos.json    # 16 scenes x 3 start poses
    python3 simulation/scenarios.py trials --seed 200 > trials.json  # 32 new scenes x 1 start pose

Every scene satisfies: target visible in the first image, both distractors in the camera's view too,
nothing in the way of the straight line to the target, and room between objects. Pure Python, no ROS.
"""
import argparse
import json
import math
import random

PROMPTS = dict(chair='go to the chair', trash_can='go to the trash can', ball='go to the ball',
               nightstand='go to the cabinet')
RADIUS = dict(chair=0.35, trash_can=0.15, ball=0.32, nightstand=0.45)   # rough half sizes, for spacing
ROOM = (-1.5, 5.5, -3.0, 3.0)
ARRIVAL_RADIUS_M, TIME_LIMIT_S = 0.50, 75.0


def bearing(robot, obj):
    angle = math.atan2(obj[1] - robot[1], obj[0] - robot[0]) - robot[2]
    return math.atan2(math.sin(angle), math.cos(angle))


def off_path(robot, target, point):
    """Distance of `point` from the segment robot -> target."""
    dx, dy = target[0] - robot[0], target[1] - robot[1]
    t = ((point[0] - robot[0]) * dx + (point[1] - robot[1]) * dy) / (dx * dx + dy * dy)
    t = min(1.0, max(0.0, t))
    return math.hypot(point[0] - robot[0] - t * dx, point[1] - robot[1] - t * dy)


def start_ok(robot, objects, target):
    goal = objects[target]
    distance = math.hypot(goal[0] - robot[0], goal[1] - robot[1]) - RADIUS[target]
    if not 1.3 <= distance <= 2.6 or abs(bearing(robot, goal)) > math.radians(22):
        return False
    for name, pose in objects.items():
        if name == target:
            continue
        if abs(bearing(robot, pose)) > math.radians(30) or off_path(robot, goal, pose) < RADIUS[name] + 0.45:
            return False
        if math.hypot(pose[0] - robot[0], pose[1] - robot[1]) < 1.2 + RADIUS[name]:
            return False
    return True


def random_start(rng):
    return [round(rng.uniform(-0.9, 0.6), 3), round(rng.uniform(-1.3, 1.3), 3), round(rng.uniform(-0.6, 0.6), 3)]


def scene(rng, target, starts):
    """Rejection sampling: draw objects, then start poses, until every rule holds."""
    while True:
        names = [target] + rng.sample(sorted(set(PROMPTS) - {target}), 2)
        objects = {n: [round(rng.uniform(1.2, ROOM[1] - 0.9), 3), round(rng.uniform(-2.1, 2.1), 3),
                       round(rng.uniform(-math.pi, math.pi), 3)] for n in names}
        if any(math.hypot(objects[a][0] - objects[b][0], objects[a][1] - objects[b][1]) < RADIUS[a] + RADIUS[b] + 0.7
               for i, a in enumerate(names) for b in names[i + 1:]):
            continue
        found = []
        for _ in range(400):
            robot = random_start(rng)
            if start_ok(robot, objects, target) and all(
                    math.hypot(robot[0] - r[0], robot[1] - r[1]) > 0.2 or abs(robot[2] - r[2]) > 0.15 for r in found):
                found.append(robot)
                if len(found) == starts:
                    return objects, found


def generate(kind, seed, scenes, starts):
    rng = random.Random(f'{kind}-{seed}')
    out = []
    targets = sorted(PROMPTS)
    for i in range(scenes):
        target = targets[i % len(targets)]
        objects, robots = scene(rng, target, starts)
        group = f'{kind}-{seed}-{i:02d}'
        for j, robot in enumerate(robots):
            out.append(dict(id=f'{group}-{j}', group=group, target=target, prompt=PROMPTS[target], robot=robot,
                            objects=objects, radius_m=ARRIVAL_RADIUS_M, time_limit_s=TIME_LIMIT_S))
    return out


def swapped(scenes):
    """The same scenes with the instruction naming a distractor instead: the one with the clearest way to it.

    In most scenes the named object is also the nearest, so a policy that ignores the words could still
    score well. Only the sentence changes here, so whatever changes in the driving is due to the words.
    """
    out = []
    for s in scenes:
        def clearance(name):
            return min(off_path(s['robot'], s['objects'][name], s['objects'][o]) - RADIUS[o]
                       for o in s['objects'] if o != name)
        target = max((n for n in sorted(s['objects']) if n != s['target']), key=clearance)
        out.append(dict(s, id=s['id'] + '-swap', target=target, prompt=PROMPTS[target], original_target=s['target'],
                        way_clear_m=round(clearance(target), 3)))
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('kind', choices=('demos', 'trials'))
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--scenes', type=int)
    a = p.parse_args()
    print(json.dumps(generate(a.kind, a.seed, a.scenes or (16 if a.kind == 'demos' else 32),
                              3 if a.kind == 'demos' else 1), indent=1))
