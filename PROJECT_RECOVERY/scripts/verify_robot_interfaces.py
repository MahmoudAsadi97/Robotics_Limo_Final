#!/usr/bin/env python3
"""Snapshot DDS graph metadata in the current domain without subscribing to sensors."""
import argparse
import datetime
import json
import os
import platform
import sys
import time
from pathlib import Path


def describe(endpoint):
    qos = endpoint.qos_profile
    return {
        "node": endpoint.node_namespace.rstrip("/") + "/" + endpoint.node_name,
        "type": endpoint.topic_type,
        "reliability": qos.reliability.name,
        "durability": qos.durability.name,
        "history": qos.history.name,
        "depth": qos.depth,
    }


def discover(seconds):
    import rclpy
    from rclpy.utilities import get_rmw_implementation_identifier

    rclpy.init(args=[])
    try:
        probe = rclpy.create_node(
            "limo_inventory_%d" % os.getpid(), use_global_arguments=False,
            enable_rosout=False, start_parameter_services=False,
        )
        try:
            time.sleep(seconds)  # DDS discovery runs on its own threads
            nodes = sorted(namespace.rstrip("/") + "/" + name
                           for name, namespace in probe.get_node_names_and_namespaces()
                           if (namespace, name) != (probe.get_namespace(), probe.get_name()))
            topics = {}
            for name, types in sorted(probe.get_topic_names_and_types()):
                endpoints = {"types": sorted(types)}
                for label, query in (("publishers", probe.get_publishers_info_by_topic),
                                     ("subscribers", probe.get_subscriptions_info_by_topic)):
                    try:
                        endpoints[label] = [describe(e) for e in query(name)
                                            if (e.node_namespace, e.node_name) !=
                                            (probe.get_namespace(), probe.get_name())]
                    except NotImplementedError:
                        endpoints[label] = None
                topics[name] = endpoints
            return {"status": "observed", "middleware": get_rmw_implementation_identifier(),
                    "other_nodes": nodes, "topics": topics}
        finally:
            probe.destroy_node()
    finally:
        rclpy.shutdown()


def role_checks(graph, mapping):
    checks = {}
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("configuration must map interface roles to a topic and type")
    for role, expected in mapping.items():
        if not isinstance(expected, dict) or not isinstance(expected.get("type"), str):
            raise ValueError("invalid type for %s" % role)
        topic = expected.get("topic")
        endpoints = graph["topics"].get(topic)
        if topic is None:
            status = "unconfigured"
        elif not isinstance(topic, str) or not topic.startswith("/"):
            raise ValueError("expected an absolute topic for %s" % role)
        elif endpoints is None:
            status = "missing_topic"
        elif endpoints["types"] != [expected["type"]]:
            status = "type_mismatch"
        elif endpoints["publishers"] is None:
            status = "unavailable_publishers"
        elif not endpoints["publishers"]:
            status = "no_publisher"
        else:
            status = "publisher_observed"
        checks[role] = {"topic": topic, "type": expected["type"], "status": status}
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=3, help="DDS discovery window, 0.1–30 s")
    parser.add_argument("--topics", type=Path, help="check the roles in a configured YAML file")
    args = parser.parse_args()
    if not 0.1 <= args.seconds <= 30:
        parser.error("--seconds must be between 0.1 and 30")
    report = {"captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "hostname": platform.node(), "discovery_seconds": args.seconds,
              "ros_distro": os.getenv("ROS_DISTRO"),
              "domain_id_env": os.getenv("ROS_DOMAIN_ID"),
              "localhost_only_env": os.getenv("ROS_LOCALHOST_ONLY"),
              "discovery_server_configured": bool(os.getenv("ROS_DISCOVERY_SERVER"))}
    try:
        report.update(discover(args.seconds))
        if args.topics:
            import yaml
            try:
                mapping = yaml.safe_load(args.topics.read_text())
            except yaml.YAMLError as error:
                raise ValueError("invalid topic YAML") from error
            report["roles"] = role_checks(report, mapping)
    except (ImportError, OSError, RuntimeError, ValueError, TypeError) as error:
        report.update(status="failed", error_type=type(error).__name__, detail=str(error))
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["status"] != "observed":
        return 2
    return int(any(role["status"] != "publisher_observed" for role in report.get("roles", {}).values()))


if __name__ == "__main__":
    sys.exit(main())
