"""One private-container ROS 2 Jazzy recording rehearsal with six synthetic topic roles."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

# The companion runner mounts only this script, the planner, and a synthetic JPEG.
from record_plan import build_plan, template


def isolation_check():
    if (not Path("/.dockerenv").exists() or set(os.listdir("/sys/class/net")) != {"lo"}
            or os.environ.get("ROS_DOMAIN_ID") != "92" or os.environ.get("ROS_LOCALHOST_ONLY") != "1"):
        raise RuntimeError("requires private container, loopback-only network and fixture domain")
    if any(Path("/dev").glob("ttyUSB*")) or any(Path("/dev").glob("ttyTHS*")) or any(Path("/dev").glob("video*")):
        raise RuntimeError("unexpected physical device")
    if any(Path("/dev").glob("nvhost*")) or Path("/var/run/docker.sock").exists():
        raise RuntimeError("unexpected GPU or engine access")


def rehearsal(root):
    import rclpy
    import rosbag2_py
    from rclpy.serialization import deserialize_message, serialize_message
    from rosidl_runtime_py.utilities import get_message

    config = template()
    config.update(experiment_id="EXP_DDS_FIXTURE_001", trajectory_id="synthetic", group_id="fixture",
                  instruction="Synthetic fixture cup", output_parent=str(root))
    for role, spec in config["topics"].items():
        spec["name"] = "/limo_offline_fixture/" + role
    argv = build_plan(config)["record_argv"]
    registry = {}
    messages = {}
    jpeg = Path("/fixture.jpg").read_bytes()
    rclpy.init(args=[])
    node = rclpy.create_node("synthetic_recorder_fixture", start_parameter_services=False, enable_rosout=False)
    try:
        for role, spec in config["topics"].items():
            cls = get_message(spec["type"])
            pub = node.create_publisher(cls, spec["name"], 10)
            msg = cls()
            if role == "rgb":
                msg.header.frame_id = "fixture_optical"
                msg.format, msg.data = "jpeg", jpeg
            elif role == "instruction":
                msg.data = config["instruction"]
            elif role == "scan":
                msg.header.frame_id = "fixture_scan"
                msg.range_min, msg.range_max = 0.1, 5.
                msg.angle_min, msg.angle_max, msg.angle_increment = -1., 1., 1.
                msg.ranges = [1., 2., 3.]
            elif role == "odometry":
                msg.header.frame_id = "fixture_odom"
                msg.child_frame_id = "fixture_base"
                msg.pose.pose.orientation.w = 1.
            registry[role] = pub
            messages[role] = msg

        log = root / "recorder.log"
        with log.open("w") as out:
            rec = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                limit = time.monotonic() + 14
                while not all(pub.get_subscription_count() == 1 for pub in registry.values()):
                    if rec.poll() is not None or time.monotonic() >= limit:
                        raise RuntimeError("recorder subscription failed: " + log.read_text()[-2200:])
                    rclpy.spin_once(node, timeout_sec=0.05)
                for _ in range(32):
                    now = node.get_clock().now().to_msg()
                    for role,pub in registry.items():
                        msg = messages[role]
                        if hasattr(msg,"header"):
                            msg.header.stamp = now
                        pub.publish(msg)
                    rclpy.spin_once(node,timeout_sec=0.04)
                time.sleep(0.25)
            finally:
                if rec.poll() is None:
                    os.killpg(rec.pid,signal.SIGINT)
                try:
                    code = rec.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(rec.pid,signal.SIGKILL)
                    rec.wait()
                    raise RuntimeError("recorder exceeded shutdown timeout")
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if code not in (0,130):
        raise RuntimeError("recorder exited %d: %s" % (code, log.read_text()[-2200:]))
    bag = root / "synthetic"
    mcaps = list(bag.glob("*.mcap"))
    if len(mcaps) != 1:
        raise RuntimeError("expected one MCAP artifact")
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id="mcap"),
                rosbag2_py.ConverterOptions("cdr","cdr"))
    types = {x.name:x.type for x in reader.get_all_topics_and_types()}
    expected = {spec["name"]:spec["type"] for spec in config["topics"].values()}
    if types != expected:
        raise RuntimeError("bag topic/type mismatch")
    counts = dict.fromkeys(types,0)
    # Normalize generated Python float fields to their actual ROS wire precision.
    wire_expected = {role: deserialize_message(serialize_message(msg), type(msg))
                     for role, msg in messages.items()}
    while reader.has_next():
        topic,data,_ = reader.read_next()
        msg = deserialize_message(data,get_message(types[topic]))
        role = topic.rsplit("/",1)[1]
        source = wire_expected[role]
        if hasattr(msg,"header"):
            if not (msg.header.stamp.sec > 0 and msg.header.frame_id == source.header.frame_id):
                raise ValueError("header mismatch")
            msg.header.stamp = source.header.stamp
        if msg != source:
            raise ValueError("payload mismatch for " + topic)
        counts[topic] += 1
    if set(counts.values()) != {32}:
        raise RuntimeError("expected 32 decoded samples per role: " + str(counts))
    file = mcaps[0]
    return {"scope":"synthetic private DDS, six named roles, zero-valued velocity fixtures",
            "timestamp_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "record_argv":argv, "recorder_exit":code, "storage":rosbag2_py.get_default_storage_id(),
            "types":types,"counts":counts,"jpeg_sha256":hashlib.sha256(jpeg).hexdigest(),
            "bag_sha256":hashlib.sha256(file.read_bytes()).hexdigest(),"bag_bytes":file.stat().st_size,
            "result":"passed","retention":"temporary fixture bag discarded after complete native CDR readback"}


if __name__ == "__main__":
    isolation_check()
    with tempfile.TemporaryDirectory() as work:
        result = rehearsal(Path(work))
    print(json.dumps(result, indent=2))
