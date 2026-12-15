import copy
import json
from pathlib import Path
import unittest

from check_command_route import inspect


FIXTURE = Path(__file__).resolve().parents[2] / "PROJECT_RECOVERY/experiments/EXP_ROUTING_001"


class RoutingTest(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads((FIXTURE / "contract.json").read_text())
        self.graph = json.loads((FIXTURE / "synthetic_graph.json").read_text())

    def report(self):
        return inspect(self.contract, self.graph)

    def test_synthetic_route_and_declared_stop_only_writer(self):
        report = self.report()
        self.assertEqual(report["issues"], [])
        self.assertFalse(report["physical_authorization"])
        self.assertIn("base/controller timeout after guard, process or link loss", report["unverified"])

    def test_unexpected_post_filter_writer(self):
        topic = self.graph["topics"]["/cmd_vel"]
        topic["publishers"].append(dict(topic["publishers"][0], node="/example/policy"))
        self.assertEqual(self.report()["graph_contract"], "mismatch")

    def test_side_channel_even_with_another_command_type(self):
        self.graph["topics"]["/drive"] = {
            "types": ["ackermann_msgs/msg/AckermannDriveStamped"],
            "publishers": [], "subscribers": [{"node": "/example/base"}]}
        self.assertIn("authority node on additional command topic /drive", self.report()["issues"])

    def test_source_disappearance_and_wrong_sensor_qos(self):
        scan = self.graph["topics"]["/scan"]
        scan["subscribers"][0]["reliability"] = "RELIABLE"
        self.graph["topics"]["/nav/teleop_cmd_vel"]["publishers"] = []
        self.assertEqual(len(self.report()["issues"]), 2)

    def test_metadata_missing_and_node_name_collision(self):
        self.graph["topics"]["/cmd_vel_safe"]["publishers"] = None
        self.graph["other_nodes"].append("/cmd_vel_guard")
        self.assertEqual(len(self.report()["issues"]), 2)

    def test_other_actuator_on_mux_output(self):
        topic = self.graph["topics"]["/cmd_vel_mux"]
        topic["subscribers"].append(dict(topic["subscribers"][0], node="/unreviewed_bridge"))
        self.assertTrue(any("unreviewed command subscribers" in i for i in self.report()["issues"]))

    def test_scope_and_unknown_qos(self):
        self.graph["localhost_only_env"] = "1"
        self.graph["topics"]["/cmd_vel_safe"]["publishers"][0]["durability"] = "SYSTEM_DEFAULT"
        self.assertEqual(len(self.report()["issues"]), 2)

    def test_rejects_repeated_topic_source_node_and_observer_disguise(self):
        for key, role, replacement in (("topics","expert","/nav/vla_cmd_vel"),
                                       ("nodes","guard","/example/base"),
                                       ("command_observers","selected",["/example/base"])):
            c = copy.deepcopy(self.contract)
            c[key][role] = replacement
            with self.assertRaises(ValueError):
                inspect(c, self.graph)

    def test_foxy_policy_names(self):
        scan = self.graph["topics"]["/scan"]["publishers"][0]
        scan.update(reliability="RMW_QOS_POLICY_RELIABILITY_RELIABLE",
                    durability="RMW_QOS_POLICY_DURABILITY_TRANSIENT_LOCAL")
        self.assertFalse(self.report()["issues"])


if __name__ == "__main__":
    unittest.main()
