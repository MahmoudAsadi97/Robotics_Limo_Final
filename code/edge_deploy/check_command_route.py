#!/usr/bin/env python3
"""Check an offline ROS graph snapshot against the two-source LIMO command contract."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

COMMAND_TYPES = {"geometry_msgs/msg/Twist", "geometry_msgs/msg/TwistStamped",
                 "ackermann_msgs/msg/AckermannDrive", "ackermann_msgs/msg/AckermannDriveStamped"}
STAGES = {
    "policy": (["policy"], ["mux"]),
    "expert": (["expert"], ["mux"]),
    "selected": (["mux"], ["safety"]),
    "filtered": (["safety"], ["guard"]),
    "base_input": (["guard"], ["base"]),
    "scan": (["scanner"], ["safety"]),
}
PARTICIPANTS = {"policy", "expert", "mux", "safety", "guard", "base", "scanner"}


def names(mapping, required):
    if set(mapping) != required:
        raise ValueError("configuration keys must be " + ", ".join(sorted(required)))
    if not all(isinstance(s, str) and s.startswith("/") and s != "/" for s in mapping.values()):
        raise ValueError("use fully qualified node and topic names")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("roles must use distinct names")


def qos_rank(value, policy):
    prefix = "RMW_QOS_POLICY_" + policy.upper() + "_"
    if isinstance(value, str) and value.startswith(prefix):
        value = value[len(prefix):]
    levels = {"reliability": ["BEST_EFFORT", "RELIABLE"], "durability": ["VOLATILE", "TRANSIENT_LOCAL"]}
    return levels[policy].index(value) if value in levels[policy] else None


def inspect(contract, graph):
    nodes, topics = contract["nodes"], contract["topics"]
    stop = contract.get("stop_only_node")
    names(nodes, PARTICIPANTS)
    names(topics, set(STAGES))
    if stop is not None and (not isinstance(stop, str) or not stop.startswith("/") or stop in nodes.values()):
        raise ValueError("stop_only_node must have a distinct fully qualified name")
    command_type = contract["command_type"]
    if command_type not in {"geometry_msgs/msg/Twist", "geometry_msgs/msg/TwistStamped"}:
        raise ValueError("select Twist or TwistStamped")
    scope = contract["scope"]
    required = {"hostname", "domain_id_env", "middleware", "localhost_only_env", "discovery_server_configured"}
    if set(scope) != required or not all(isinstance(scope[k], str) and scope[k] for k in
                                        ("hostname","domain_id_env","middleware")):
        raise ValueError("set the intended host, domain, middleware and discovery settings")
    if not isinstance(scope["discovery_server_configured"], bool):
        raise ValueError("discovery_server_configured must be boolean")
    observers = contract.get("command_observers", {})
    if not isinstance(observers, dict) or set(observers) - (set(STAGES) - {"scan"}):
        raise ValueError("command_observers must map command stages to subscriber names")
    known = set(nodes.values())
    if stop is not None:
        known.add(stop)
    for allowed in observers.values():
        if (not isinstance(allowed, list) or not all(isinstance(name, str) and name.startswith("/")
                and name not in known for name in allowed) or len(set(allowed)) != len(allowed)):
            raise ValueError("list distinct observers separate from authority nodes")

    issues = []
    if graph.get("status") != "observed":
        issues.append("graph discovery did not finish")
    for field in sorted(required):
        if field not in graph or graph[field] != scope[field]:
            issues.append("discovery scope mismatch: " + field)
    observed_nodes = Counter(graph["other_nodes"])
    for node in sorted(known):
        if observed_nodes[node] != 1:
            issues.append("expected one discoverable node " + node)

    for stage, (writers, readers) in STAGES.items():
        topic = topics[stage]
        expected_type = "sensor_msgs/msg/LaserScan" if stage == "scan" else command_type
        expected_writers = [nodes[name] for name in writers]
        expected_readers = [nodes[name] for name in readers]
        if stage == "selected" and stop is not None:
            expected_writers.append(stop)
            expected_readers.append(stop)
        item = graph["topics"].get(topic)
        if item is None:
            issues.append("missing topic " + topic)
            continue
        if item.get("types") != [expected_type]:
            issues.append("wrong or ambiguous type on " + topic)
        pubs, subs = item.get("publishers"), item.get("subscribers")
        if not isinstance(pubs, list) or not isinstance(subs, list):
            issues.append("unavailable endpoints on " + topic)
            continue
        if Counter(p["node"] for p in pubs) != Counter(expected_writers):
            issues.append("unexpected, duplicate or missing publisher on " + topic)
        counts = Counter(s["node"] for s in subs)
        for reader in expected_readers:
            if counts[reader] != 1:
                issues.append("expected one subscription by %s on %s" % (reader, topic))
        if stage != "scan":
            unknown = set(counts) - set(expected_readers) - set(observers.get(stage, []))
            if unknown:
                issues.append("unreviewed command subscribers on %s: %s" % (topic, ", ".join(sorted(unknown))))
        for endpoint in pubs + subs:
            if endpoint.get("type") != expected_type:
                issues.append("endpoint type differs from topic on " + topic)
        for pub in pubs:
            for sub in subs:
                if sub["node"] not in expected_readers:
                    continue
                for policy in ("reliability", "durability"):
                    offer = qos_rank(pub.get(policy), policy)
                    request = qos_rank(sub.get(policy), policy)
                    if offer is None or request is None or offer < request:
                        issues.append("unverified %s on %s from %s to %s" % (
                            policy, topic, pub["node"], sub["node"]))

    # Look beyond the configured topic names for a second actuator, safety or mux input.
    for name, item in graph["topics"].items():
        if name in topics.values() or not (set(item["types"]) & COMMAND_TYPES):
            continue
        for direction in ("publishers", "subscribers"):
            endpoints = item.get(direction)
            if not isinstance(endpoints, list):
                issues.append("unavailable endpoints on additional command topic " + name)
            elif any(e["node"] in known for e in endpoints):
                issues.append("authority node on additional command topic " + name)
    return {"graph_contract": "mismatch" if issues else "matched",
            "scope": scope, "issues": sorted(set(issues)), "physical_authorization": False,
            "unverified": ["discovery completeness and node identity",
                           "arbitration, lock and zero-only writer behavior",
                           "fresh LiDAR, transform and active collision monitor",
                           "base/controller timeout after guard, process or link loss",
                           "propulsion isolation, physical stop and braking"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("snapshot", type=Path, help="saved verify_robot_interfaces.py JSON or labeled fixture")
    args = parser.parse_args()
    try:
        report = inspect(json.loads(args.contract.read_text()), json.loads(args.snapshot.read_text()))
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as error:
        parser.exit(2, "invalid routing input: %s\n" % error)
    print(json.dumps(report, indent=2))
    return int(report["graph_contract"] != "matched")


if __name__ == "__main__":
    sys.exit(main())
