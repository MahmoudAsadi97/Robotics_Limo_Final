#!/usr/bin/env python3
"""Measure stationary camera, laser, IMU and odometry stream health."""
import argparse
from bisect import bisect_left
import datetime
from functools import partial
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time

TYPES = {"rgb": "sensor_msgs/msg/Image", "depth": "sensor_msgs/msg/Image",
         "scan": "sensor_msgs/msg/LaserScan", "imu": "sensor_msgs/msg/Imu",
         "odometry": "nav_msgs/msg/Odometry"}
NS = 1_000_000_000
MAX_SAMPLES = 3000  # per stream, including higher-than-expected rates


def sample(role, msg, receive_ns, ros_ns, front_angle, half_angle):
    """Keep only timing and payload descriptors. Image pixels and ranges stay local."""
    stamp = msg.header.stamp
    row = {"role": role, "receipt_ns": receive_ns, "ros_now_ns": ros_ns,
           "stamp_ns": stamp.sec * NS + stamp.nanosec, "frame_id": msg.header.frame_id}
    if role == "scan":
        limits_ok = (math.isfinite(msg.range_min) and math.isfinite(msg.range_max)
                     and 0 <= msg.range_min < msg.range_max)
        valid = sum(math.isfinite(r) and msg.range_min <= r <= msg.range_max for r in msg.ranges)
        geometry_ok = (math.isfinite(msg.angle_min) and math.isfinite(msg.angle_max)
                       and math.isfinite(msg.angle_increment) and msg.angle_increment != 0
                       and abs(msg.angle_min + (len(msg.ranges)-1) * msg.angle_increment
                               - msg.angle_max) <= abs(msg.angle_increment) + 1e-5)
        front_valid = sum(
            math.isfinite(r) and msg.range_min <= r <= msg.range_max
            and abs(math.remainder(msg.angle_min + i * msg.angle_increment - front_angle,
                                   2 * math.pi)) <= half_angle
            for i, r in enumerate(msg.ranges)) if geometry_ok and limits_ok else 0
        row.update(beams=len(msg.ranges), in_range=valid, front_in_range=front_valid, positive_infinity=sum(
            r == math.inf for r in msg.ranges), payload_ok=limits_ok and geometry_ok and front_valid > 0)
    elif role == "imu":
        values = []
        for field in ("angular_velocity", "linear_acceleration", "orientation"):
            if getattr(msg, field + "_covariance")[0] == -1:
                continue
            vector = getattr(msg, field)
            values.extend((vector.x, vector.y, vector.z))
            if field == "orientation":
                values.append(vector.w)
        row["payload_ok"] = bool(values) and all(math.isfinite(v) for v in values)
    elif role == "odometry":
        pose, twist = msg.pose.pose, msg.twist.twist
        vectors = (pose.position, pose.orientation, twist.linear, twist.angular)
        finite = (all(math.isfinite(coord) for vec in vectors for coord in (vec.x, vec.y, vec.z))
                  and math.isfinite(pose.orientation.w))
        row.update(child_frame=msg.child_frame_id, payload_ok=bool(msg.child_frame_id) and finite)
        if finite:
            row.update(position_m=[pose.position.x, pose.position.y, pose.position.z],
                       forward_mps=twist.linear.x, yaw_rate_rps=twist.angular.z)
    else:
        row.update(width=msg.width, height=msg.height, step=msg.step, encoding=msg.encoding,
                   payload_ok=(msg.width > 0 and msg.height > 0 and msg.step > 0
                               and bool(msg.encoding) and len(msg.data) == msg.step * msg.height))
    return row


def summarize(rows, roles, max_age_s, max_gap_s, begin_ns, end_ns):
    results = {}
    by_role = {role: [] for role in roles}
    for row in rows:
        by_role[row["role"]].append(row)
    for role, stream in by_role.items():
        stamps = [r["stamp_ns"] for r in stream]
        receipts = [r["receipt_ns"] for r in stream]
        ages = [(r["ros_now_ns"] - r["stamp_ns"]) / NS for r in stream]
        gaps = [(b-a)/NS for a, b in zip([begin_ns] + receipts, receipts + [end_ns])]
        span = receipts[-1] - receipts[0] if len(receipts) > 1 else 0
        frames = sorted(set(r["frame_id"] for r in stream))
        regressions = sum(b <= a for a, b in zip(stamps, stamps[1:]))
        invalid_stamp = sum(s <= 0 for s in stamps)
        invalid_payload = sum(r["payload_ok"] is not True for r in stream)
        stale = sum(age > max_age_s for age in ages)
        future = sum(age < 0 for age in ages)
        healthy = (len(stream) >= 2 and frames != [""] and len(frames) == 1
                   and not (invalid_stamp or regressions or invalid_payload or stale or future)
                   and min(gaps) >= 0 and max(gaps) <= max_gap_s)
        results[role] = {"samples": len(stream), "mean_received_hz":
                         ((len(receipts)-1)*NS/span) if span > 0 else None,
                         "max_gap_s_including_window_edges": max(gaps),
                         "min_age_s": min(ages) if ages else None,
                         "max_age_s": max(ages) if ages else None,
                         "frames": frames, "invalid_stamp": invalid_stamp,
                         "nonincreasing_stamp": regressions, "invalid_payload": invalid_payload,
                         "stale": stale, "future": future, "passed": healthy}
    # Each RGB stamp gets its nearest scan stamp independently (a scan may be reused).
    scan_stamps = sorted(r["stamp_ns"] for r in by_role.get("scan", []) if r["stamp_ns"] > 0)
    offsets = []
    for row in by_role.get("rgb", []):
        stamp = row["stamp_ns"]
        if scan_stamps and stamp > 0:
            i = bisect_left(scan_stamps, stamp)
            offsets.append(min(abs(stamp-s) for s in scan_stamps[max(i-1, 0):i+1]) / 1e6)
    return {"streams": results, "passed": bool(results) and all(s["passed"] for s in results.values()),
            "rgb_to_nearest_scan_skew_ms": {"pairs": len(offsets),
            "median": statistics.median(offsets) if offsets else None,
            "max": max(offsets) if offsets else None}}


def analyze(folder):
    meta = json.loads((folder / "metadata.json").read_text())
    with (folder / "samples.jsonl").open() as source:
        report = summarize((json.loads(line) for line in source), meta["topics"],
                           meta["max_age_s"], meta["max_gap_s"], meta["begin_receipt_ns"],
                           meta["end_receipt_ns"])
    report["end_reason"] = meta["end_reason"]
    report["passed"] = report["passed"] and meta["end_reason"] == "duration_reached"
    return report


def capture(args):
    import yaml
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image, Imu, LaserScan
    from nav_msgs.msg import Odometry

    if not args.approved_and_supervised or not args.experiment_id:
        raise ValueError("physical approval for this experiment and present supervision required")
    if args.hostname != platform.node() or args.domain_id != int(os.getenv("ROS_DOMAIN_ID", "0")):
        raise ValueError("host or active ROS domain differs from the approved configuration")
    if not (0 < args.seconds <= 20 and math.isfinite(args.max_age_s) and args.max_age_s > 0
            and math.isfinite(args.max_gap_s) and args.max_gap_s > 0):
        raise ValueError("expected duration in (0, 20] and positive finite timing limits")
    if not (math.isfinite(args.front_angle_deg) and 0 < args.front_half_angle_deg <= 180):
        raise ValueError("specify measured scanner mounting and a valid front sector")
    if len(set(args.roles)) != len(args.roles):
        raise ValueError("roles must be unique")
    try:
        mapping = yaml.safe_load(args.topics.read_text())
    except yaml.YAMLError as error:
        raise ValueError("invalid topic YAML") from error
    topics = {}
    for role in args.roles:
        entry = mapping[role]
        topic = entry["topic"]
        if not isinstance(topic, str) or not topic.startswith("/") or entry["type"] != TYPES[role]:
            raise ValueError("set a verified absolute topic and expected type for " + role)
        topics[role] = topic
    if len(set(topics.values())) != len(topics):
        raise ValueError("roles require distinct topics")
    args.folder.mkdir(mode=0o700, exist_ok=False)
    # Keep the attempt identifiable if middleware or discovery fails before acquisition.
    intent = {"experiment_id": args.experiment_id, "hostname": args.hostname,
              "ros_domain_id": args.domain_id, "topics": topics,
              "captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "requested_duration_s": args.seconds, "max_age_s": args.max_age_s,
              "max_gap_s": args.max_gap_s, "qos": "sensor_data",
              "front_angle_deg": args.front_angle_deg, "front_half_angle_deg": args.front_half_angle_deg}
    (args.folder / "request.json").write_text(json.dumps(intent, indent=2) + "\n")
    rclpy.init(args=[])
    try:
        node = rclpy.create_node("stationary_sensor_check_%d" % os.getpid(),
                                 enable_rosout=False, start_parameter_services=False,
                                 use_global_arguments=False)
        try:
            time.sleep(2)  # discover existing publishers before subscribing
            for role, topic in topics.items():
                publishers = node.get_publishers_info_by_topic(topic)
                if len(publishers) != 1 or publishers[0].topic_type != TYPES[role]:
                    raise ValueError("require one existing publisher of expected type on " + topic)
            started = time.monotonic_ns()
            deadline = started + int(args.seconds * NS)
            meta = dict(intent, begin_receipt_ns=started, deadline_receipt_ns=deadline, end_reason="interrupted")
            counts = {role: 0 for role in topics}
            last_stamp = {}
            first_frame = {}
            last_received = dict.fromkeys(topics, started)
            with (args.folder / "samples.jsonl").open("x", buffering=1) as stream:
                def on_message(role, msg):
                    now = time.monotonic_ns()
                    if now >= deadline:
                        return
                    row = sample(role, msg, now, node.get_clock().now().nanoseconds,
                                 math.radians(args.front_angle_deg), math.radians(args.front_half_angle_deg))
                    stream.write(json.dumps(row, allow_nan=False) + "\n")
                    counts[role] += 1
                    age_s = (row["ros_now_ns"] - row["stamp_ns"]) / NS
                    if not row["payload_ok"] or row["stamp_ns"] <= 0 or not 0 <= age_s <= args.max_age_s:
                        meta["end_reason"] = "invalid_or_stale_sample"
                    if row["stamp_ns"] <= last_stamp.get(role, 0):
                        meta["end_reason"] = "nonincreasing_stamp"
                    if not row["frame_id"] or first_frame.setdefault(role, row["frame_id"]) != row["frame_id"]:
                        meta["end_reason"] = "invalid_frame"
                    last_stamp[role] = row["stamp_ns"]
                    if now - last_received[role] > args.max_gap_s * NS:
                        meta["end_reason"] = "receipt_timeout"
                    last_received[role] = now
                    if counts[role] >= MAX_SAMPLES:
                        meta["end_reason"] = "sample_limit"
                try:
                    for role, topic in topics.items():
                        msg_type = {"rgb": Image, "depth": Image, "imu": Imu,
                                    "odometry": Odometry, "scan": LaserScan}[role]
                        node.create_subscription(msg_type, topic, partial(on_message, role),
                                                 qos_profile_sensor_data)
                    while meta["end_reason"] == "interrupted":
                        now = time.monotonic_ns()
                        if min(now, deadline) - min(last_received.values()) > args.max_gap_s * NS:
                            meta["end_reason"] = "receipt_timeout"
                        elif now >= deadline:
                            meta["end_reason"] = "duration_reached"
                        else:
                            rclpy.spin_once(node, timeout_sec=min(0.02, (deadline - now) / NS))
                finally:
                    finished = time.monotonic_ns()
                    meta["end_receipt_ns"] = min(finished, deadline)
                    meta["capture_loop_finished_ns"] = finished
                    (args.folder / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
        finally:
            node.destroy_node()
    finally:
        if rclpy.ok():
            rclpy.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    analysis = modes.add_parser("analyze", help="read saved metadata and sample descriptors offline")
    analysis.add_argument("folder", type=Path)
    live = modes.add_parser("capture", help="operator-supervised sampling of existing sensor topics")
    live.add_argument("folder", type=Path, help="new directory in an approved experiment")
    live.add_argument("--topics", required=True, type=Path)
    live.add_argument("--roles", required=True, nargs="+", choices=TYPES)
    live.add_argument("--experiment-id", required=True)
    live.add_argument("--hostname", required=True)
    live.add_argument("--domain-id", required=True, type=int)
    live.add_argument("--approved-and-supervised", action="store_true", required=True)
    live.add_argument("--seconds", type=float, default=20)
    live.add_argument("--front-angle-deg", type=float, required=True)
    live.add_argument("--front-half-angle-deg", type=float, required=True)
    live.add_argument("--max-age-s", type=float, default=0.5)
    live.add_argument("--max-gap-s", type=float, default=0.5)
    args = parser.parse_args()
    try:
        if args.mode == "capture":
            capture(args)
        result = analyze(args.folder)
    except (OSError, ImportError, RuntimeError, TypeError, KeyError, ValueError) as error:
        parser.exit(2, "%s\n" % error)
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(not result["passed"])


if __name__ == "__main__":
    sys.exit(main())
