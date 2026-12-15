"""Verify the displayed path uses the occupancy grid frame and rotated origin."""
import math
import unittest

try:
    from geometry_msgs.msg import PoseStamped
except ModuleNotFoundError as error:
    if error.name != 'geometry_msgs':
        raise
    raise unittest.SkipTest('ROS message packages are required for this fixture') from error
from nav_msgs.msg import OccupancyGrid, Path
import numpy as np

from view_grid import GridPlan


class DisplayPathTest(unittest.TestCase):
    def test_rotated_grid_and_mismatched_frames(self):
        grid = OccupancyGrid()
        grid.header.frame_id = 'map'
        grid.info.width = grid.info.height = 12
        grid.info.resolution = 1.
        grid.info.origin.position.x = 4.
        grid.info.origin.orientation.z = grid.info.origin.orientation.w = math.sqrt(.5)
        grid.data = [0] * 144
        view = GridPlan()
        view.set_grid(grid)
        path = Path()
        path.header.frame_id = 'map'
        for y in (1.5, 6.5):
            pose = PoseStamped()
            pose.pose.position.x, pose.pose.position.y = .5, y
            path.poses.append(pose)
        view.path = path
        img, label = view.render()
        self.assertEqual(label, 'blue line')
        self.assertGreater(int(img[8, 4, 0]), int(img[8, 4, 2]))
        path.header.frame_id = 'odom'
        clear, label = view.render()
        self.assertEqual(label, 'path and grid frames differ')
        self.assertTrue(np.array_equal(clear, view.base))


if __name__ == '__main__':
    unittest.main()
