"""Private ROS integration fixture. Only synthetic scans, transforms, maps and planner actions."""
from contextlib import contextmanager
import copy
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import time

from tracking import track
from handoff import Limits, checked_target, check_safety, fixture_goal

import rclpy
from rclpy.action import ActionClient
from rclpy.qos import QoSProfile, DurabilityPolicy
from geometry_msgs.msg import PoseStamped, TransformStamped
from lifecycle_msgs.srv import ChangeState
from nav2_msgs.action import ComputePathToPose
from nav2_msgs.srv import GetCostmap
from nav_msgs.msg import OccupancyGrid
from sensor_msgs.msg import LaserScan
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def transform(stamp, parent, child, x):
    tf = TransformStamped()
    tf.header.frame_id, tf.child_frame_id, tf.header.stamp = parent, child, stamp
    tf.transform.translation.x = x
    tf.transform.rotation.w = 1.0
    return tf


def room_scan(stamp, x):
    scan = LaserScan()
    scan.header.stamp, scan.header.frame_id = stamp, 'laser_link'
    scan.angle_min, scan.angle_max, scan.angle_increment = -math.pi, math.pi, math.pi / 180
    scan.range_min, scan.range_max, scan.scan_time = .03, 12.0, .1
    for i in range(361):
        a = -math.pi + i * math.pi / 180
        dx, dy = math.cos(a), math.sin(a)
        # Exact ray intersections with a synthetic 5 x 4 m room.
        tx = ((2.5 if dx > 0 else -2.5) - x) / dx if abs(dx) > 1e-8 else math.inf
        ty = 2.0 / abs(dy) if abs(dy) > 1e-8 else math.inf
        scan.ranges.append(min(tx, ty))
    return scan


def cell(grid, x, y):
    info = grid.info
    col = math.floor((x - info.origin.position.x) / info.resolution)
    row = math.floor((y - info.origin.position.y) / info.resolution)
    require(0 <= col < info.width and 0 <= row < info.height, 'point outside fixture map')
    return row * info.width + col


class Rehearsal:
    def __init__(self):
        self.node = rclpy.create_node('fixture')
        self.tf = TransformBroadcaster(self.node)
        self.fixed = StaticTransformBroadcaster(self.node)
        self.fixed.sendTransform(transform(self.stamp(), 'base_footprint', 'laser_link', 0.0))
        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.scan_pub = self.node.create_publisher(LaserScan, '/scan', 10)
        self.maps = []
        self.node.create_subscription(OccupancyGrid, '/map', self.maps.append, qos)
        self.feed_map = self.node.create_publisher(OccupancyGrid, '/fixture_map', qos)
        self.planner = ActionClient(self.node, ComputePathToPose, '/compute_path_to_pose')
        self.x = 0.0

    def stamp(self):
        return self.node.get_clock().now().to_msg()

    def tick(self):
        stamp = self.stamp()
        self.tf.sendTransform(transform(stamp, 'odom_fused', 'base_footprint', self.x))
        self.scan_pub.publish(room_scan(stamp, self.x))
        rclpy.spin_once(self.node, timeout_sec=.03)
        time.sleep(.025)

    def wait(self, predicate, description, seconds=10):
        deadline = time.monotonic() + seconds
        while not predicate():
            require(time.monotonic() < deadline, 'timeout waiting for ' + description)
            self.tick()

    def call(self, future, name):
        self.wait(future.done, name)
        return future.result()

    def activate(self, name):
        client = self.node.create_client(ChangeState, '/' + name + '/change_state')
        self.wait(client.service_is_ready, name + ' lifecycle')
        for change in (1, 3):
            req = ChangeState.Request()
            req.transition.id = change
            require(self.call(client.call_async(req), name).success, 'lifecycle failure ' + name)

    def map_room(self):
        self.activate('slam_toolbox')
        for x in (0., .24, .48, .24, 0., -.24, -.48, -.24, 0.):
            self.x = x
            end = time.monotonic() + .5
            self.wait(lambda: time.monotonic() >= end, 'synthetic odometry')
        self.wait(lambda: self.maps and self.maps[-1].data.count(100) > 30, 'occupied walls')
        grid = self.maps[-1]
        origin = grid.info.origin.orientation
        require(max(abs(origin.x), abs(origin.y), abs(origin.z), abs(abs(origin.w)-1)) < 1e-6,
                'fixture exporter expects an axis-aligned map')
        require(grid.header.frame_id == 'map' and abs(grid.info.resolution-.05) < 1e-6,
                'unexpected mapping frame or resolution')
        require(abs(grid.info.width*grid.info.resolution-5) <= .15 and
                abs(grid.info.height*grid.info.resolution-4) <= .15, 'mapped room size disagrees with fixture')
        for x in (-1., 0., 1.):
            require(grid.data[cell(grid, x, 0)] == 0, 'expected free interior')
        return grid

    def path(self, start, goal):
        req = ComputePathToPose.Goal()
        req.planner_id, req.use_start = 'GridBased', True
        for field, xy in [('start', start), ('goal', goal)]:
            pose = PoseStamped()
            pose.header.frame_id, pose.header.stamp = 'map', self.stamp()
            pose.pose.position.x, pose.pose.position.y = xy
            pose.pose.orientation.w = 1.0
            setattr(req, field, pose)
        handle = self.call(self.planner.send_goal_async(req), 'planner acceptance')
        require(handle.accepted, 'planner rejected test request')
        return self.call(handle.get_result_async(), 'planned path')

    def routes(self, original, goal):
        self.feed_map.publish(original)
        self.activate('planner_server')
        self.wait(self.planner.server_is_ready, 'planner action')
        costs = self.node.create_client(GetCostmap, '/global_costmap/get_costmap')
        self.wait(costs.service_is_ready, 'costmap')
        output = {}
        for case in ('clear', 'detour', 'blocked'):
            grid = copy.deepcopy(original)
            if case != 'clear':
                for i in range(len(grid.data)):
                    x = grid.info.origin.position.x + (i % grid.info.width + .5) * grid.info.resolution
                    y = grid.info.origin.position.y + (i // grid.info.width + .5) * grid.info.resolution
                    if abs(x) <= .18 and (case == 'blocked' or abs(y) <= .45):
                        grid.data[i] = 100
            grid.header.stamp = self.stamp()
            self.feed_map.publish(grid)

            def costmap_current():
                cm = self.call(costs.call_async(GetCostmap.Request()), 'costmap reply').map
                for x, y in [(0., 0.), (0., 1.)]:
                    m = cm.metadata
                    col = math.floor((x-m.origin.position.x)/m.resolution) if m.resolution else -1
                    row = math.floor((y-m.origin.position.y)/m.resolution) if m.resolution else -1
                    if not (0 <= col < m.size_x and 0 <= row < m.size_y):
                        return False
                    observed = cm.data[row*m.size_x+col]
                    expected = grid.data[cell(grid, x, y)]
                    if observed != (254 if expected == 100 else 0):
                        return False
                return True

            self.wait(costmap_current, 'costmap ' + case)
            response = self.path((-1., 0.), goal)
            poses = [p.pose.position for p in response.result.path.poses]
            if case == 'blocked':
                require(response.status == 6 and response.result.error_code == ComputePathToPose.Result.NO_VALID_PATH
                        and not poses, 'expected explicit no-path result')
            else:
                require(response.status == 4 and len(poses) > 1, 'expected path in ' + case)
                require(math.hypot(poses[-1].x-goal[0], poses[-1].y-goal[1]) < .1, 'wrong endpoint')
                for first, last in zip(poses, poses[1:]):
                    steps = max(1, math.ceil(math.hypot(last.x-first.x, last.y-first.y)/.02))
                    for j in range(steps+1):
                        t = j/steps
                        require(grid.data[cell(grid, first.x+t*(last.x-first.x), first.y+t*(last.y-first.y))] == 0,
                                'path crosses unknown or occupied cell')
                if case == 'detour':
                    require(max(abs(p.y) for p in poses) > .45, 'expected detour around obstruction')
            output[case] = dict(poses=len(poses), error_code=response.result.error_code,
                                max_abs_y_m=round(max((abs(p.y) for p in poses), default=0), 3))
            if poses:
                output[case]["tracking"] = track(grid, poses, (-1., 0.), goal)
        return output


def main():
    report = json.loads(Path('/target.json').read_text())
    target = checked_target(report)
    if target is None:
        print(json.dumps(dict(target_status=report['target_status'], routes_requested=0, command_publications=0)))
        return
    if report['policy']['actions'][0][0] <= 0:
        print(json.dumps(dict(target_status='nonforward_policy', routes_requested=0, command_publications=0)))
        return
    safety = check_safety(report, Limits(**json.loads(Path('/limits.json').read_text())))
    goal = fixture_goal(target)
    with ros_stack():
        fixture = Rehearsal()
        grid = fixture.map_room()
        routes = fixture.routes(grid, goal)
        print(json.dumps(dict(source='synthetic range and odometry on Jetson', frame=grid.header.frame_id,
                              resolution_m=grid.info.resolution, width=grid.info.width, height=grid.info.height,
                              free_cells=grid.data.count(0), occupied_cells=grid.data.count(100),
                              origin_xy=[grid.info.origin.position.x, grid.info.origin.position.y],
                              cells_rle=[[v,sum(1 for _ in group)] for v,group in itertools.groupby(grid.data)],
                              room_dimensions_m=[5,4], selected=target['name'], prompt=report['prompt'],
                              goal_xy_m=goal, safety=safety, command_publications=0,
                              routes=routes), indent=2))


@contextmanager
def ros_stack():
    rclpy.init()
    proc = []
    try:
        # Distances and transforms are synthesized here. No controller or base node starts.
        for executable, args in [
            ('slam_toolbox/async_slam_toolbox_node', ['--params-file',
             '/opt/ros/jazzy/share/slam_toolbox/config/mapper_params_online_async.yaml',
             '-p','odom_frame:=odom_fused','-p','base_frame:=base_footprint',
             '-p','map_update_interval:=0.5','-p','max_laser_range:=6.0','-p','minimum_travel_distance:=0.15',
             '-p','minimum_time_interval:=0.1']),
            ('nav2_planner/planner_server', ['--params-file','/testing/integration/planner.yaml'])]:
            proc.append(subprocess.Popen(['/opt/ros/jazzy/lib/'+executable,'--ros-args',*args],
                                         stdout=sys.stderr, stderr=sys.stderr))
        yield
    finally:
        for child in proc:
            child.terminate()
        for child in proc:
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
