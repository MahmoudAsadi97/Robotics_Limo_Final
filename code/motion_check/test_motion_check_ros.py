"""End-to-end runner checks against the simulated robot in a private, localhost-only ROS domain.

Skipped when rclpy is unavailable. Needs `source /opt/ros/foxy/setup.bash`.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
try:
    import rclpy  # noqa: F401
    HAVE_ROS = True
except ImportError:
    HAVE_ROS = False


@unittest.skipUnless(HAVE_ROS, 'source a ROS 2 setup file to run the fixture tests')
class Runner(unittest.TestCase):
    def setUp(self):
        self.env = dict(os.environ, ROS_DOMAIN_ID='97', ROS_LOCALHOST_ONLY='1', PYTHONDONTWRITEBYTECODE='1')
        self.out = Path(tempfile.mkdtemp(prefix='motion-check-test-'))
        self.fixture = None

    def tearDown(self):
        if self.fixture:
            self.fixture.terminate()
            self.fixture.wait(timeout=10)
            self.fixture.stdout.close()

    def start(self, *args):
        self.fixture = subprocess.Popen([sys.executable, '-B', str(HERE / 'fixture_robot.py'), *args],
                                        env=self.env, stdout=subprocess.PIPE, text=True)
        self.assertEqual(self.fixture.stdout.readline().strip(), 'fixture ready')
        time.sleep(2.0)

    def run_check(self, test, stdin):
        return subprocess.run([sys.executable, '-B', str(HERE / 'motion_check.py'), test, '--profile', 'classroom', '--out', str(self.out)],
                              env=self.env, input=stdin, text=True, capture_output=True, timeout=90)

    def test_good_robot_passes_forward_and_command_loss(self):
        self.start()
        host = socket.gethostname()
        result = self.run_check('preflight', '')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.run_check('forward', host + '\n0.10\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('forward: PASS', result.stdout)
        result = self.run_check('command-loss', host + '\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_wrong_host_name_publishes_nothing(self):
        self.start()
        result = self.run_check('forward', 'not-this-robot\n')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Nothing was published', result.stdout)

    def test_missing_watchdog_is_detected(self):
        self.start('--no-watchdog')
        result = self.run_check('command-loss', socket.gethostname() + '\n')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('FAIL  stops_without_zero', result.stdout)

    def test_inverted_turn_is_detected(self):
        self.start('--turn-sign', '-1')
        result = self.run_check('turn-left', socket.gethostname() + '\n')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('FAIL  turn_direction', result.stdout)

    def test_lidar_block_and_missing_obstacle(self):
        self.start('--front', '0.30')
        result = self.run_check('lidar-block', socket.gethostname() + '\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.run_check('lidar-approach', socket.gethostname() + '\n')
        self.assertEqual(result.returncode, 2)   # obstacle not in 0.7-1.2 m: refused before driving
        self.assertIn('NOT STARTED', result.stdout)

    def test_safety_stop_while_approaching(self):
        self.start('--front', '1.0', '--stop-range', '0.40')
        result = self.run_check('lidar-approach', socket.gethostname() + '\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PASS  stopped_by_safety', result.stdout)


if __name__ == '__main__':
    unittest.main()
