"""End-to-end bridge checks: simulated robot, camera and LiDAR in a private localhost-only ROS
domain, plus a running policy server. Skipped unless rclpy imports and VLA_TEST_SOCKET and
VLA_TEST_JPEG point at a live server socket and a test image.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parent / 'motion_check' / 'fixture_robot.py'
SOCKET = os.environ.get('VLA_TEST_SOCKET')
JPEG = os.environ.get('VLA_TEST_JPEG')
try:
    import rclpy  # noqa: F401
    HAVE_ROS = True
except ImportError:
    HAVE_ROS = False


@unittest.skipUnless(HAVE_ROS and SOCKET and JPEG, 'needs ROS 2, VLA_TEST_SOCKET and VLA_TEST_JPEG')
class Bridge(unittest.TestCase):
    def setUp(self):
        self.env = dict(os.environ, ROS_DOMAIN_ID='97', ROS_LOCALHOST_ONLY='1', PYTHONDONTWRITEBYTECODE='1')
        self.tmp = Path(tempfile.mkdtemp(prefix='vla-bridge-test-'))
        self.pose = self.tmp / 'pose.txt'
        self.fixture = None

    def tearDown(self):
        if self.fixture:
            self.fixture.terminate()
            self.fixture.wait(timeout=10)
            self.fixture.stdout.close()

    def start(self, *args):
        self.fixture = subprocess.Popen([sys.executable, '-B', str(FIXTURE), '--camera', JPEG,
                                         '--pose-file', str(self.pose), *args],
                                        env=self.env, stdout=subprocess.PIPE, text=True)
        self.assertEqual(self.fixture.stdout.readline().strip(), 'fixture ready')
        time.sleep(2.0)

    def bridge(self, trial, *extra, stdin=''):
        cmd = [sys.executable, '-B', str(HERE / 'vla_node.py'), '--profile', 'classroom', '--prompt', 'chair', '--socket', SOCKET,
               '--image-topic', '/camera/color/image_raw/compressed', '--trial-id', trial,
               '--out', str(self.tmp), *extra]
        result = subprocess.run(cmd, env=self.env, input=stdin, text=True, capture_output=True, timeout=120)
        summary = self.tmp / trial / 'summary.json'
        return result, json.loads(summary.read_text()) if summary.exists() else None

    def x(self):
        return float(self.pose.read_text().split()[0])

    def test_shadow_never_moves_the_robot(self):
        self.start('--front', '3.0')
        result, summary = self.bridge('shadow', '--budget-s', '4')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((summary['mode'], summary['outcome']), ('shadow', 'timeout'))
        self.assertGreater(summary['decisions'].get('drive', 0), 10, summary)
        self.assertLess(summary['infer_ms']['p95'], 100)
        self.assertEqual(self.x(), 0.0)

    def test_drive_moves_forward_and_stops_at_obstacle(self):
        self.start('--front', '0.75', '--stop-range', '0')
        result, summary = self.bridge('drive', '--drive', '--budget-s', '30', stdin=socket.gethostname() + '\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((summary['mode'], summary['outcome']), ('drive', 'lidar_stop'), summary)
        time.sleep(1.0)
        moved = self.x()
        self.assertGreater(moved, 0.25)            # drove toward the obstacle
        self.assertLess(moved, 0.75 - 0.30)        # and stopped with clearance (stop range 0.40 + coast)

    def test_drive_refuses_without_confirmation(self):
        self.start()
        result, _ = self.bridge('refused', '--drive', stdin='wrong-host\n')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Nothing was published', result.stdout)
        self.assertEqual(self.x(), 0.0)


if __name__ == '__main__':
    unittest.main()
