#!/usr/bin/env python3
"""Replay labeled graph mutations using saved JSON. No ROS or Docker calls."""
import copy
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "code/edge_deploy"))
from check_command_route import inspect


def faults(graph):
    yield "nominal_synthetic", graph
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/cmd_vel_safe"]["publishers"].append(
        dict(alternate["topics"]["/cmd_vel_safe"]["publishers"][0], node="/example/teleop"))
    yield "expert_bypasses_filter", alternate
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/cmd_vel"]["publishers"].append(
        dict(alternate["topics"]["/cmd_vel"]["publishers"][0], node="/example/policy"))
    yield "policy_bypasses_lidar", alternate
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/scan"]["publishers"].clear()
    yield "laser_publisher_missing", alternate
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/cmd_vel_safe"]["publishers"] = None
    yield "guard_publishers_unavailable", alternate
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/manual_chassis"] = {
        "types": ["ackermann_msgs/msg/AckermannDrive"],
        "publishers": [{"node": "/legacy_teleop"}], "subscribers": [{"node": "/example/base"}]}
    yield "second_base_input", alternate
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/scan"]["subscribers"][0]["reliability"] = "RELIABLE"
    yield "incompatible_scan_reader", alternate
    alternate = copy.deepcopy(graph)
    alternate["middleware"] = "rmw_cyclonedds_cpp"
    yield "scope_changed", alternate
    alternate = copy.deepcopy(graph)
    alternate["topics"]["/cmd_vel_mux"]["publishers"].append(
        dict(alternate["topics"]["/cmd_vel_mux"]["publishers"][0], node="/unknown_watchdog"))
    yield "unreviewed_writer_to_filter", alternate


def main():
    c = json.loads((HERE / "contract.json").read_text())
    g = json.loads((HERE / "synthetic_graph.json").read_text())
    results = {}
    for case, snapshot in faults(g):
        result = inspect(c, snapshot)
        expected = "matched" if case == "nominal_synthetic" else "mismatch"
        if result["graph_contract"] != expected:
            raise ValueError("unexpected result for " + case)
        results[case] = {"graph_contract": result["graph_contract"], "issues": result["issues"]}
    # Keep the whole predicted deployment scope distinct from this earlier localhost-only capture.
    previous = REPO / "PROJECT_RECOVERY/evidence/environment/20261211-jetson/graph-16.json"
    old = json.loads(previous.read_text())
    c["scope"]["hostname"] = old["hostname"]
    observed = inspect(c, old)
    print(json.dumps({"synthetic": results, "historical_localhost_graph": {
        "path": str(previous.relative_to(REPO)),
        "sha256": hashlib.sha256(previous.read_bytes()).hexdigest(),
        "graph_contract": observed["graph_contract"], "issues": observed["issues"]}}, indent=2))


if __name__ == "__main__":
    main()
