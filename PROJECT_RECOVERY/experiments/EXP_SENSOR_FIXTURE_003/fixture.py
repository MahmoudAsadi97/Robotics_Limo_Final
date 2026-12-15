"""Exercise the sensor-health observer with three generated ROS message streams."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import sensor_health

ROLES = ("rgb", "depth", "scan")
ROOT = Path("/tmp/fixture")
FOLDER = ROOT / "capture"
TOPICS = {k: {"topic": "/offline_sensor_fixture/" + k, "type": sensor_health.TYPES[k]} for k in ROLES}


def require_fixture():
    if (platform.node() != "sensor-observer-fixture" or not Path("/.dockerenv").exists()
            or os.environ.get("ROS_DOMAIN_ID") != "92" or os.environ.get("ROS_LOCALHOST_ONLY") != "1"
            or set(os.listdir("/sys/class/net")) != {"lo"} or Path("/var/run/docker.sock").exists()):
        raise RuntimeError("run inside the isolated test container")
    for pattern in ("video*", "ttyUSB*", "ttyACM*", "ttyTHS*", "ydlidar", "bus/usb", "nvhost*", "nvidia*"):
        if any(Path("/dev").glob(pattern)):
            raise RuntimeError("test container exposes a physical device")


def capture():
    # A simulated guard input exercises the existing observer only after the fixture isolation check.
    # This value represents no approval by a person and is never used with a robot namespace.
    args = argparse.Namespace(approved_and_supervised=True, experiment_id="EXP_SENSOR_FIXTURE_003",
                              hostname="sensor-observer-fixture", domain_id=92, roles=ROLES,
                              topics=ROOT / "topics.json", folder=FOLDER, seconds=20,
                              max_age_s=0.5, max_gap_s=0.5, front_angle_deg=0, front_half_angle_deg=180)
    sensor_health.capture(args)


def run():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image, LaserScan

    ROOT.mkdir()
    (ROOT / "topics.json").write_text(json.dumps(TOPICS))
    rclpy.init(args=[])
    node = rclpy.create_node("synthetic_sensor_source", start_parameter_services=False, enable_rosout=False)
    try:
        messages = {}
        publishers = {}
        for role in ROLES:
            cls = LaserScan if role == "scan" else Image
            msg = cls()
            msg.header.frame_id = "fixture_" + role
            if role == "scan":
                msg.angle_min, msg.angle_max, msg.angle_increment = -1., 1., 1.
                msg.range_min, msg.range_max = .1, 5.
                msg.ranges = [1., 2., 3.]
            else:
                msg.width, msg.height = 8, 8
                msg.step, msg.encoding = (24, "rgb8") if role == "rgb" else (16, "16UC1")
                msg.data = bytes(msg.step * msg.height)
            messages[role] = msg
            publishers[role] = node.create_publisher(cls, TOPICS[role]["topic"], qos_profile_sensor_data)
        with subprocess.Popen([sys.executable, __file__, "capture"]) as observer:
            end = time.monotonic() + 30
            while observer.poll() is None and time.monotonic() < end:
                stamp = node.get_clock().now().to_msg()
                for role in ROLES:
                    messages[role].header.stamp = stamp
                    publishers[role].publish(messages[role])
                time.sleep(0.1)
            if observer.poll() is None:
                observer.kill()
                raise RuntimeError("observer failed to terminate")
            if observer.returncode:
                raise RuntimeError("observer exited with error")
        meta = json.loads((FOLDER / "metadata.json").read_text())
        rows = [json.loads(s) for s in (FOLDER / "samples.jsonl").read_text().splitlines()]
        counts = Counter(r["role"] for r in rows)
        report = sensor_health.analyze(FOLDER)
        expected = {"rgb": "rgb8", "depth": "16UC1"}
        for row in rows:
            role = row["role"]
            assert row["frame_id"] == "fixture_" + role
            if role == "scan":
                assert row["beams"] == row["in_range"] == row["front_in_range"] == 3
            else:
                assert row["height"] == row["width"] == 8 and row["encoding"] == expected[role]
        assert all(counts[k] == report["streams"][k]["samples"] for k in ROLES)
        result = dict(kind="generated RGB, depth and scan; offline isolated DDS", metadata=meta,
                      duration_s=(meta["end_receipt_ns"]-meta["begin_receipt_ns"])/1e9,
                      counts=counts, report=report,
                      observer_sha256=hashlib.sha256(Path(sensor_health.__file__).read_bytes()).hexdigest(),
                      fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        print(json.dumps(dict(result=result, rows=rows)))
        if not report["passed"] or result["duration_s"] < 20:
            raise RuntimeError("fixture failed observer criteria")
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    require_fixture()
    if sys.argv[1:] == ["capture"]:
        capture()
    else:
        run()
