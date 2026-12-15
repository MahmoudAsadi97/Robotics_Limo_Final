import importlib.util
import json
import sys
import tempfile
import math
import subprocess
from unittest.mock import MagicMock, patch
from pathlib import Path
from types import SimpleNamespace
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "PROJECT_RECOVERY" / "scripts"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


health = load_script("sensor_health")
graph = load_script("verify_robot_interfaces")


def row(role, t, **changes):
    values = dict(role=role, receipt_ns=t, ros_now_ns=t+10, stamp_ns=t, frame_id="test", payload_ok=True)
    return dict(values, **changes)


class HealthTests(unittest.TestCase):
    def test_interleaved_rate_and_nearest_skew(self):
        rows = [row("rgb", 100000000), row("scan", 110000000),
                row("scan", 200000000), row("rgb", 220000000), row("rgb", 225000000)]
        result = health.summarize(rows, ["rgb","scan"], .5, .5, 0, 300000000)
        self.assertTrue(result["passed"])
        self.assertEqual(result["streams"]["rgb"]["mean_received_hz"], 16)
        self.assertEqual(result["rgb_to_nearest_scan_skew_ms"], {"pairs": 3, "median": 20, "max": 25})

    def test_missing_stale_regressing_and_trailing_gap(self):
        rows = [row("scan", 100, ros_now_ns=900000100), row("scan", 200, stamp_ns=90, payload_ok=False)]
        result = health.summarize(rows, ["rgb","scan"], .5, .5, 0, 2000000000)
        self.assertFalse(result["passed"])
        self.assertIsNone(result["streams"]["rgb"]["mean_received_hz"])
        scan = result["streams"]["scan"]
        self.assertEqual((scan["invalid_payload"], scan["nonincreasing_stamp"], scan["stale"]), (1,1,1))
        self.assertGreater(scan["max_gap_s_including_window_edges"], 1.99)

    def test_laser_requires_return_in_verified_front(self):
        ns = SimpleNamespace
        scan = ns(header=ns(stamp=ns(sec=1,nanosec=0), frame_id="laser"),
                  angle_min=-1., angle_max=1., angle_increment=1.,
                  range_min=.05, range_max=8., ranges=[.5, math.inf, math.nan])
        first = health.sample("scan", scan, 0, 0, 0, .1)
        self.assertEqual(first["positive_infinity"], 1)
        self.assertFalse(first["payload_ok"])
        self.assertTrue(health.sample("scan", scan, 0, 0, -1., .1)["payload_ok"])

    def test_image_truncation(self):
        ns = SimpleNamespace
        img = ns(header=ns(stamp=ns(sec=1,nanosec=0), frame_id="cam"),
                 height=2, width=2, step=6, encoding="bgr8", data=bytes(11))
        self.assertFalse(health.sample("rgb",img,0,0,0,1)["payload_ok"])

    def test_imu_covariance_sentinel_and_nonfinite_odometry(self):
        ns = SimpleNamespace
        header = ns(stamp=ns(sec=1,nanosec=1), frame_id="body")
        vec = ns(x=0., y=0., z=0., w=1.)
        imu = ns(header=header, angular_velocity=vec, linear_acceleration=vec, orientation=vec,
                 angular_velocity_covariance=[0], linear_acceleration_covariance=[-1],
                 orientation_covariance=[-1])
        self.assertTrue(health.sample("imu", imu, 0, 0, 0, 1)["payload_ok"])
        imu.angular_velocity_covariance = [-1]
        self.assertFalse(health.sample("imu", imu, 0, 0, 0, 1)["payload_ok"])
        odom = ns(header=header, child_frame_id="base", pose=ns(pose=ns(position=vec, orientation=vec)),
                  twist=ns(twist=ns(linear=vec, angular=vec)))
        self.assertTrue(health.sample("odometry", odom, 0, 0, 0, 1)["payload_ok"])
        vec.x = math.inf
        self.assertFalse(health.sample("odometry", odom, 0, 0, 0, 1)["payload_ok"])

    def test_nvpmodel_partial_query_cannot_look_fully_observed(self):
        import preflight
        result = subprocess.CompletedProcess([], 0, stdout="NV Power Mode: 15W\n0",
                                             stderr="NVPM ERROR: failed to read PARAM EMC")
        with patch.object(preflight.subprocess, "run", return_value=result):
            self.assertEqual(preflight.power_mode()["status"], "partial")

    def test_capture_deadline_excludes_late_callbacks_and_preserves_earlier_fault(self):
        for callback_offset, frame, reason, expected_count in (
                (9_000_000, "cam", "duration_reached", 1),
                (10_000_000, "cam", "duration_reached", 0),
                (12_000_000, "cam", "duration_reached", 0),
                (6_000_000, "", "invalid_frame", 1)):
            with self.subTest(offset=callback_offset), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                start = health.NS
                clock = [start]
                node = MagicMock()
                ros = MagicMock()
                ros.create_node.return_value = node
                node.get_publishers_info_by_topic.return_value = [SimpleNamespace(topic_type=health.TYPES["rgb"])]
                node.get_clock.return_value.now.return_value.nanoseconds = start
                stamp = SimpleNamespace(sec=1, nanosec=0)
                image = SimpleNamespace(header=SimpleNamespace(stamp=stamp, frame_id=frame), height=1,
                                        width=1, step=1, encoding="mono8", data=bytes(1))
                def spin_once(node, timeout_sec):
                    self.assertLessEqual(timeout_sec, .010)
                    clock[0] = start + callback_offset
                    node.create_subscription.call_args.args[2](image)
                    # Emulate scheduling jitter after callback dispatch.
                    clock[0] = start + 13_000_000
                ros.spin_once.side_effect = spin_once
                mapping = {"rgb": {"topic": "/fixture/rgb", "type": health.TYPES["rgb"]}}
                topics = root / "topics.json"
                topics.write_text(json.dumps(mapping))
                args = SimpleNamespace(approved_and_supervised=True, experiment_id="unit_fixture",
                                       hostname=health.platform.node(), domain_id=92, roles=["rgb"],
                                       topics=topics, folder=root / "capture", seconds=.010,
                                       max_age_s=.5, max_gap_s=.5, front_angle_deg=0, front_half_angle_deg=180)
                mods = {"rclpy": ros, "rclpy.qos": MagicMock(), "sensor_msgs.msg": MagicMock(),
                        "nav_msgs.msg": MagicMock(), "yaml": SimpleNamespace(safe_load=json.loads)}
                with patch.dict(sys.modules, mods), patch.dict(health.os.environ, ROS_DOMAIN_ID="92"), \
                        patch.object(health.time, "sleep"), patch.object(health.time, "monotonic_ns", side_effect=lambda: clock[0]):
                    health.capture(args)
                rows = (args.folder / "samples.jsonl").read_text().splitlines()
                self.assertEqual(len(rows), expected_count)
                meta = json.loads((args.folder / "metadata.json").read_text())
                self.assertEqual(meta["end_reason"], reason)
                self.assertEqual(meta["end_receipt_ns"], start + 10_000_000)
                self.assertEqual(meta["capture_loop_finished_ns"], start + 13_000_000)

    def test_graph_discovery_does_not_infer_endpoint_from_name(self):
        report = {"topics":{"/found":{"types":["x"],"publishers":[]}}}
        mapping = {"a":{"topic":None,"type":"x"}, "b":{"topic":"/found","type":"x"},
                   "c":{"topic":"/other","type":"x"}, "d":{"topic":"/found","type":"z"}}
        statuses = [v["status"] for v in graph.role_checks(report, mapping).values()]
        self.assertEqual(statuses, ["unconfigured","no_publisher","missing_topic","type_mismatch"])


if __name__ == "__main__":
    unittest.main()
