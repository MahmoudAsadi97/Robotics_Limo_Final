"""Operator-requested physical course, shared with the device-free mission rehearsal."""
import math
from statistics import median

STANDOFF = .65
MAX_RADIUS = 3.0
HOME_ERROR = .12
YAW_ERROR = math.radians(10)


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def distance(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])


def choose(observations, home):
    # Each entry is one settled frame. Distinct frames must agree on each candidate.
    tracks = []
    for frame in observations:
        used = set()
        for point in sorted(frame):
            matches = [i for i, t in enumerate(tracks) if distance(t[-1], point) <= .20]
            if len(matches) > 1 or any(i in used for i in matches):
                raise ValueError('overlapping box tracks')
            if matches:
                tracks[matches[0]].append(point)
                used.add(matches[0])
            else:
                used.add(len(tracks))
                tracks.append([point])
    if not tracks:
        raise ValueError('no box in the observed sweep')
    if any(len(t) < 2 for t in tracks):
        raise ValueError('a candidate lacks a second supporting frame')
    centers = sorted(((median(p[0] for p in t), median(p[1] for p in t)) for t in tracks),
                     key=lambda p: distance(home, p))
    if len(centers) > 1 and distance(home, centers[1])-distance(home, centers[0]) <= .20:
        raise ValueError('nearest two candidates have indistinguishable ranges')
    if distance(home, centers[0]) > MAX_RADIUS:
        raise ValueError('nearest box outside course radius')
    return centers[0]


def run_course(robot):
    home = robot.pose()
    robot.state('home_saved', pose=home)
    views = list(robot.observe())
    # Four signed increments in each direction allow observations at rest every 45 degrees.
    for sign in (-1, 1):
        for step in range(4):
            angle = sign*math.pi/4
            before = robot.pose()
            robot.state('sweeping', relative_degrees=sign*45, step=step+1)
            robot.spin(angle)
            after = robot.pose()
            if abs(wrap(after[2]-before[2]-angle)) > YAW_ERROR or distance(after, home) > HOME_ERROR:
                raise ValueError('measured sweep differs from requested rotation')
            views.extend(robot.observe())
        expected = home[2] + (-math.pi if sign == -1 else 0)
        if abs(wrap(robot.pose()[2]-expected)) > YAW_ERROR:
            raise ValueError('sweep endpoint heading mismatch')
    box = choose(views, home)
    x, y, yaw = robot.pose()
    direction = math.atan2(box[1]-y, box[0]-x)
    robot.state('confirming_target', target_xy=box)
    turn = wrap(direction-yaw)
    if abs(turn) > .04:
        robot.spin(turn)
    confirm(robot.observe(), box)
    if distance((x, y), box) < STANDOFF-.12:
        raise ValueError('box already inside stand-off')
    if distance((x, y), box) > STANDOFF+.08:
        goal = (box[0]-STANDOFF*math.cos(direction), box[1]-STANDOFF*math.sin(direction), direction)
        robot.state('approaching', goal=goal)
        robot.navigate(goal)
    confirm(robot.observe(), box)
    arrival = robot.pose()
    if abs(distance(arrival, box)-STANDOFF) > .15:
        raise ValueError('measured arrival outside stand-off tolerance')
    robot.state('box_reached', pose=arrival)
    robot.state('returning_home', goal=home)
    robot.navigate(home)
    final = robot.pose()
    if distance(final, home) > HOME_ERROR or abs(wrap(final[2]-home[2])) > YAW_ERROR:
        raise ValueError('home pose outside tolerance')
    robot.state('returned_home', pose=final, error_m=distance(final,home))


def confirm(frames, target):
    if len(frames) < 2 or any(sum(distance(target,p) <= .20 for p in frame) != 1 for frame in frames):
        raise ValueError('target no longer confirmed at its mapped position')
