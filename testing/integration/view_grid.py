"""Render a 2D ROS occupancy grid and a same-frame Nav2 path on bounded display pixels."""
import math

import cv2
import numpy as np


class GridPlan:
    def __init__(self):
        self.base = self.info = self.path = None
        self.frame = ''

    def set_grid(self, msg):
        w, h = msg.info.width, msg.info.height
        if not 0 < w * h == len(msg.data) <= 4 * 1024 * 1024:
            raise ValueError('unsupported grid dimensions')
        scale = min(1., 768 / max(w, h))
        cells = np.asarray(msg.data).reshape(h, w)
        if scale < 1:
            cells = cv2.resize(cells.astype(np.float32), (max(1, round(w * scale)), max(1, round(h * scale))),
                               interpolation=cv2.INTER_NEAREST)
        pixels = np.where(cells < 0, 145, 255 - np.clip(cells, 0, 100) * 2.55).astype(np.uint8)
        self.base = cv2.cvtColor(np.flipud(pixels), cv2.COLOR_GRAY2BGR)
        self.frame, self.info = msg.header.frame_id, msg.info

    def render(self):
        image = self.base.copy()
        path, info = self.path, self.info
        if path is None or not path.poses:
            return image, 'waiting for path'
        if len(path.poses) > 2048:
            return image, 'path exceeds display limit'
        if not self.frame or path.header.frame_id != self.frame or any(
                p.header.frame_id not in ('', self.frame) for p in path.poses):
            return image, 'path and grid frames differ'
        q = info.origin.orientation
        if not math.isclose(q.w*q.w + q.z*q.z, 1., abs_tol=.001) or abs(q.x) + abs(q.y) > .001:
            return image, 'grid orientation unavailable or nonplanar'
        c, s = q.w*q.w - q.z*q.z, 2*q.w*q.z
        origin = info.origin.position
        xy = np.array([(p.pose.position.x-origin.x,p.pose.position.y-origin.y) for p in path.poses])
        if not np.isfinite(xy).all() or not math.isfinite(info.resolution) or info.resolution <= 0:
            return image, 'invalid grid or path coordinates'
        h, w = image.shape[:2]
        cells = xy @ np.array([[c,-s],[s,c]]) / info.resolution
        px = np.floor(cells * [w/info.width, h/info.height])
        px[:, 1] = h-1-px[:, 1]
        if not np.isfinite(px).all() or np.max(np.abs(px)) >= 2**30:
            return image, 'path coordinates exceed display bounds'
        points = px.astype(np.int32)
        color = (245, 100, 25)
        if len(points) == 1:
            cv2.circle(image, tuple(points[0]), 2, color, -1)
        else:
            cv2.polylines(image, [points], False, color, thickness=2)
        return image, 'blue line'
