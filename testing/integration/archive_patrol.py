"""Plan the November patrol using a private archived map and synthetic pose tracking."""
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
import yaml
from nav_msgs.msg import OccupancyGrid
from nav2_msgs.srv import GetCostmap

from box_mission import planning_grid
from ros_rehearsal import Rehearsal, cell, require, ros_stack, transform
from tracking import track


def load_assignment(path):
    root = 'Labo_ROS_Noah__Mahmoud__Kilian/'
    with ZipFile(path) as archive:
        config = yaml.safe_load(archive.read(root + 'maps/arena_v2.yaml'))
        entries = yaml.safe_load(archive.read(root + 'config/patrol_waypoints.yaml'))['waypoints']
        pgm = archive.read(root + 'maps/' + config['image'])
    require(config['mode'] == 'trinary' and config['origin'][2] == 0, 'expected axis-aligned trinary map')
    pixels = cv2.imdecode(np.frombuffer(pgm, np.uint8), cv2.IMREAD_GRAYSCALE)
    require(pixels is not None, 'invalid map image')
    probability = np.flipud(pixels).astype(float) / 255
    if not config['negate']:
        probability = 1 - probability
    cells = np.full(probability.shape, -1, dtype=np.int8)
    cells[probability < config['free_thresh']] = 0
    cells[probability > config['occupied_thresh']] = 100
    grid = OccupancyGrid()
    grid.header.frame_id = 'map'
    grid.info.height, grid.info.width = cells.shape
    grid.info.origin.position.x, grid.info.origin.position.y = config['origin'][:2]
    grid.info.origin.orientation.w = 1.
    grid.info.resolution = config['resolution']
    grid.data = cells.ravel().tolist()
    require([p['name'] for p in entries] == ['B', 'B_turn', 'C', 'A'], 'unexpected assignment route')
    return grid, entries, hashlib.sha256(pgm).hexdigest()


def replay():
    original, goals, digest = load_assignment(Path('/target.json'))
    planning = planning_grid(original)
    fixture = Rehearsal()
    fixture.fixed.sendTransform(transform(fixture.stamp(), 'map', 'odom_fused', 0.))
    planning.header.stamp = fixture.stamp()
    fixture.feed_map.publish(planning)
    fixture.activate('planner_server')
    fixture.wait(fixture.planner.server_is_ready, 'planner')
    costs = fixture.node.create_client(GetCostmap, '/global_costmap/get_costmap')
    fixture.wait(costs.service_is_ready, 'global costmap')
    def received_map():
        cm = fixture.call(costs.call_async(GetCostmap.Request()), 'costmap').map
        meta = cm.metadata
        if (meta.size_x, meta.size_y) != (planning.info.width, planning.info.height):
            return False
        return (abs(meta.origin.position.x - planning.info.origin.position.x) < 1e-5
                and abs(meta.origin.position.y - planning.info.origin.position.y) < 1e-5
                and abs(meta.resolution - planning.info.resolution) < 1e-6
                and all(v == 0 or (v == 100 and c == 254) or (v == -1 and c >= 253)
                        for v, c in zip(planning.data, cm.data)))
    fixture.wait(received_map, 'archived grid in planner costmap')
    home = goals[-1]
    xy = (home['x'], home['y'])
    heading = 2 * math.atan2(home['qz'], home['qw'])
    legs = []
    for goal in goals:
        target = (goal['x'], goal['y'])
        require(all(planning.data[cell(planning, *point)] == 0 for point in (xy, target)),
                'endpoint lacks clearance at ' + goal['name'])
        response = fixture.path(xy, target)
        points = [pose.pose.position for pose in response.result.path.poses]
        require(response.status == 4 and not response.result.error_code and points,
                'no route to ' + goal['name'])
        stats = track(original, points, xy, target, initial_yaw=heading)
        xy = stats['final_xy']
        # The tracking fixture uses a circular footprint. In-place yaw is idealized.
        heading = 2 * math.atan2(goal['qz'], goal['qw'])
        legs.append(dict(goal=goal['name'], planned_poses=len(points),
                         endpoint_error_m=stats['endpoint_error_m'], traveled_m=stats['traveled_m']))
    return dict(source='archived arena_v2 map and patrol waypoints', pgm_sha256=digest,
                dimensions=[original.info.width, original.info.height], resolution_m=round(original.info.resolution, 4),
                planner='Navfn A*', pose_source='simulated tracking with idealized waypoint headings',
                legs=legs, home_position_error_m=round(math.hypot(xy[0]-home['x'], xy[1]-home['y']), 4),
                wheel_commands=0)


if __name__ == '__main__':
    with ros_stack():
        print(json.dumps(replay(), indent=2))
