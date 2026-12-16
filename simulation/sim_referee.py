#!/usr/bin/env python3
"""Referee of the simulation: places a layout and reports what really happened. Simulation only.

Runs inside the simulation container (started by sim_entry.sh). It never publishes a velocity.

  /sim/layout   (std_msgs/String, JSON)  in:  {"id", "robot": [x, y, yaw], "objects": {name: [x, y, yaw]},
                                               "radius_m": 0.5}; objects it does not name leave the room
  /sim/referee  (std_msgs/String, JSON)  out, 20 Hz: layout id, simulation time, true robot pose, distance
                                               travelled, contact, and for every object in the room the
                                               distance from the LiDAR origin to its nearest surface

The distance to an object is taken from the simulated LiDAR itself (the returns that fall on that
object), which is what a tape measure from the LiDAR to the object would give on the real course.
"first_within" is the first object that came within radius_m; "contact" latches any touch of the
robot body since the layout was placed.
"""
import json
import math

from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.pose_pb2 import Pose
from gz.transport13 import Node as GzNode
from nav_msgs.msg import Odometry
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from ros_gz_interfaces.msg import Contacts
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String

# name -> radius of a circle around the model origin that contains the whole object (for attributing
# LiDAR returns; layouts keep objects further apart than these circles)
OBJECTS = dict(chair=0.50, trash_can=0.35, ball=0.50, nightstand=0.65)
LIDAR_X = 0.105


class Referee:
    def __init__(self, node):
        self.node, self.gz = node, GzNode()
        self.layout = dict(id=None, objects={}, radius_m=0.5)
        self.pose = self.last_xy = None
        self.travelled, self.first_within, self.contact = 0.0, None, []
        self.distance, self.nearest = {}, None
        self.placed_ns = 0
        reliable = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
        self.out = node.create_publisher(String, '/sim/referee', reliable)
        node.create_subscription(String, '/sim/layout', self.on_layout, reliable)
        node.create_subscription(Odometry, '/sim/ground_truth', self.on_truth, qos_profile_sensor_data)
        node.create_subscription(LaserScan, '/scan', self.on_scan, qos_profile_sensor_data)
        node.create_subscription(Contacts, '/sim/contacts', self.on_contacts, qos_profile_sensor_data)

    def set_pose(self, name, x, y, yaw):
        req = Pose()
        req.name = name
        req.position.x, req.position.y, req.position.z = x, y, 0.01 if name == 'limo' else 0.0
        req.orientation.z, req.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        for _ in range(5):
            ok, rep = self.gz.request('/world/arena/set_pose', req, Pose, Boolean, 3000)
            if ok and rep.data:
                return
        raise RuntimeError(f'set_pose failed for {name}')

    def on_layout(self, msg):
        try:
            layout = json.loads(msg.data)
            objects = {k: [float(x) for x in v] for k, v in layout.get('objects', {}).items()}
            if set(objects) - set(OBJECTS) or any(len(v) != 3 for v in objects.values()):
                raise ValueError('unknown object or bad pose')
            for i, name in enumerate(OBJECTS):
                self.set_pose(name, *objects.get(name, (20.0, 2.5 * i, 0.0)))
            if 'robot' in layout:
                self.set_pose('limo', *[float(x) for x in layout['robot']])
        except (ValueError, TypeError, RuntimeError) as exc:
            self.node.get_logger().error(f'layout rejected: {exc}')
            return
        self.layout = dict(id=layout.get('id'), objects=objects, radius_m=float(layout.get('radius_m', 0.5)))
        self.pose = self.last_xy = None
        self.travelled, self.first_within, self.contact, self.distance, self.nearest = 0.0, None, [], {}, None
        self.placed_ns = self.node.get_clock().now().nanoseconds

    def on_truth(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        self.pose = (p.x, p.y, yaw)
        if self.last_xy is not None:
            step = math.hypot(p.x - self.last_xy[0], p.y - self.last_xy[1])
            if step < 0.2:   # a larger jump is the referee moving the robot
                self.travelled += step
        self.last_xy = (p.x, p.y)
        stamp = msg.header.stamp
        self.out.publish(String(data=json.dumps(dict(
            layout_id=self.layout['id'], t=stamp.sec + stamp.nanosec / 1e9, robot=[round(v, 4) for v in self.pose],
            speed=round(math.hypot(msg.twist.twist.linear.x, msg.twist.twist.linear.y), 4),
            travelled_m=round(self.travelled, 4), contact=self.contact, first_within=self.first_within,
            distance={k: round(v, 3) for k, v in self.distance.items()}, nearest_front=self.nearest,
            objects=self.layout['objects'], radius_m=self.layout['radius_m']))))

    def on_scan(self, msg):
        if self.pose is None:
            return
        x0, y0, yaw = self.pose
        lx, ly = x0 + LIDAR_X * math.cos(yaw), y0 + LIDAR_X * math.sin(yaw)
        distance, front = {}, None
        for i, r in enumerate(msg.ranges):
            if not (msg.range_min <= r <= msg.range_max):
                continue
            a = msg.angle_min + i * msg.angle_increment
            if abs(a) <= math.radians(30) and (front is None or r < front):
                front = r
            px, py = lx + r * math.cos(yaw + a), ly + r * math.sin(yaw + a)
            for name, (ox, oy, _) in self.layout['objects'].items():
                if math.hypot(px - ox, py - oy) <= OBJECTS[name] and r < distance.get(name, math.inf):
                    distance[name] = r
        self.distance, self.nearest = distance, None if front is None else round(front, 3)
        if self.first_within is None and distance:
            name = min(distance, key=distance.get)
            if distance[name] <= self.layout['radius_m']:
                self.first_within = name

    def on_contacts(self, msg):
        if self.node.get_clock().now().nanoseconds - self.placed_ns < 500_000_000:
            return   # messages still in flight from the previous scene
        for contact in msg.contacts:
            for entity in (contact.collision1.name, contact.collision2.name):
                other = entity.split('::')[0]
                if other not in ('limo', 'room') and other not in self.contact:
                    self.contact.append(other)
                if other == 'room' and 'wall' in entity and 'wall' not in self.contact:
                    self.contact.append('wall')


def main():
    rclpy.init()
    node = rclpy.create_node('sim_referee')
    Referee(node)
    rclpy.spin(node)


if __name__ == '__main__':
    main()
