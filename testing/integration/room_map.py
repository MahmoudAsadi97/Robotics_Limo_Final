"""Room map for LM-003520. The scanner and both independent obstacle layers keep /scan."""
from collections import deque
import json
import os
import sys
import time

import sensor_tf
from search_map import BODY_SCAN, LASER_X, SAMPLE_NS, UNIT, mapping_copy, stamp


def create_map(*, filter_body):
    import array
    import math
    import numpy as np
    from rclpy.time import Time
    from tf2_ros import TransformException
    from sensor_msgs.msg import LaserScan
    sys.path.insert(0, '/course/install/limo_nav2/lib/limo_nav2')
    from live_map import Grid, LiveMap

    class RoomMap(LiveMap):
        def __init__(self):
            super().__init__()
            self.history = deque(maxlen=6)
            self.filtered = None
            if filter_body:
                self.filtered = self.create_publisher(LaserScan, BODY_SCAN, 1)
            # Never publish the overlay's artificial infinity rays.
            self.destroy_publisher(self.clear_pub)

        def grid_msg(self, data):
            # Nav2 rejects an entire clearing polygon if a single corner is
            # outside the grid. A single-view SLAM map can end at the LiDAR.
            # Keep each original measurement at the same world location.
            msg = super().grid_msg(data)
            info = msg.info
            border = 1 + math.ceil(math.hypot(.161 + .01, .110 + .01) / info.resolution)
            cells = np.asarray(msg.data, dtype=np.int8).reshape(info.height, info.width)
            padded = np.pad(cells, border, constant_values=-1)
            info.height, info.width = padded.shape
            info.origin.position.x -= border * info.resolution
            info.origin.position.y -= border * info.resolution
            msg.data = array.array('b', padded.tobytes())
            return msg

        def on_map(self, msg):
            i = msg.info
            grid = Grid(i.resolution, i.origin.position.x, i.origin.position.y, i.width, i.height)
            self.live.set_map(grid, msg.data)
            # Keep the course grid alignment and low obstacle history. Restore
            # exact SLAM cells, including isolated obstacles and unknowns.
            self.live.base = np.asarray(msg.data, dtype=np.int8).reshape(i.height, i.width)
            self.header = msg.header
            self.publish()

        def on_scan(self, msg):
            if self.filtered is None:
                return
            now = time.time_ns()
            if (not 0 <= now-stamp(msg) <= SAMPLE_NS
                    or self.count_publishers('/scan') != 1):
                self.history.clear()
                return
            try:
                mount = self.tf.lookup_transform('base_link', 'laser_link', Time())
            except TransformException:
                self.history.clear()
                return
            if not sensor_tf.same(sensor_tf.pose(mount), [LASER_X,0.,-.034,0.,0.,0.,1.]):
                raise RuntimeError('Unexpected scanner mount for body filtering')
            if self.history and not 0 < stamp(msg)-stamp(self.history[-1]) <= SAMPLE_NS:
                self.history.clear()
            self.history.append(msg)
            mapped, count = mapping_copy(list(self.history))
            if mapped is None:
                return
            self.filtered.publish(mapped)
            self.scans += 1
            if self.scans % 50 == 1:
                print(json.dumps(dict(event='mapping_scan', source='/scan', topic=BODY_SCAN,
                                      removed=count, stamp_ns=stamp(msg))), flush=True)
            if self.live.grid is None or self.scans % self.every:
                return
            try:
                frame = self.tf.lookup_transform(self.map_frame, mapped.header.frame_id,
                                                 Time.from_msg(mapped.header.stamp))
            except TransformException:
                return
            # Only measured finite endpoints can add or withdraw map votes.
            t, q = frame.transform.translation, frame.transform.rotation
            ranges = np.asarray(mapped.ranges)
            valid = np.isfinite(ranges) & (ranges >= mapped.range_min) & (ranges <= mapped.range_max)
            angles = mapped.angle_min + np.flatnonzero(valid)*mapped.angle_increment
            yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
            if self.live.add_scan(t.x, t.y, angles+yaw, ranges[valid]):
                self.dirty = True

        def on_low(self, msg):
            if self.live.grid is None:
                return
            low = self.to_map(msg)
            # No radial free_robot() eraser. Only same-exposure floor evidence
            # can withdraw a low obstacle, never a missing laser reading.
            floor = []
            if filter_body and self.floor is not None and stamp(self.floor)==stamp(msg):
                floor = self.to_map(self.floor)
            if low is not None and self.live.add_low(low, [] if floor is None else floor):
                self.dirty = True

        def on_clear(self, request, response):
            response.success = False
            response.message = 'Retaining virtual and low obstacles for this session'
            return response

    return RoomMap()


if __name__ == '__main__':
    import rclpy
    from rclpy.executors import ExternalShutdownException
    if os.environ.get('LIMO_ROBOT_LABEL') != UNIT:
        raise RuntimeError('Missing LM-003520 mapping profile')
    rclpy.init()
    node = create_map(filter_body=True)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
