"""Integration with a small, genuinely CDR-encoded synthetic MCAP trial."""

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from mcap_ros2.writer import Writer
except ImportError:
    Writer = None


ROOT = Path(__file__).resolve().parent
NS = 10 ** 9


@unittest.skipUnless(Writer, "install mcap-ros2-support for this integration test")
class McapImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.bag = self.directory / "synthetic-trial.mcap"
        self.annotations = self.directory / "annotations.csv"
        self.annotations.write_text(
            "run_id,time_s,event,value\nsynthetic-full,2,trial_start,\n"
            "synthetic-full,48,trial_end,ARRIVED\n", encoding="utf-8"
        )

    def write_bag(self, messages):
        with self.bag.open("wb") as stream:
            writer = Writer(stream)
            string = writer.register_msgdef("std_msgs/msg/String", "string data")
            for second, topic, value in messages:
                writer.write_message(topic, string, {"data": value},
                                     log_time=(1_700_000_000 + second) * NS)
            writer.finish()

    def convert(self):
        return subprocess.run([
            sys.executable, str(ROOT / "mcap_events.py"), str(self.bag),
            "--annotations", str(self.annotations), "--run-id", "synthetic-full",
        ], text=True, capture_output=True)

    def test_extract_and_score(self):
        self.write_bag([
            (0, "/irrelevant", "earliest message anchors the bag time"),
            (1, "/mission/target_class", "pretrial chatter"),
            (4, "/mission/target_class", "bottle"),
            (5, "/mission/state", "SEARCH"),
            (7, "/mission/state", "LOCALIZE"),  # Localization failed and search resumed.
            (8, "/mission/state", "SEARCH"),
            (20, "/mission/state", "LOCALIZE"),
            (21, "/mission/state", "RETURN"),
            (28, "/safety/intervention", '{"reason":"slowdown"}'),
            (48, "/mission/state", "ARRIVED"),
            (49, "/safety/intervention", '{"reason":"late"}'),
        ])
        result = self.convert()
        self.assertEqual(result.returncode, 0, result.stderr)
        events = self.directory / "events.csv"
        events.write_text(result.stdout, encoding="utf-8")
        with events.open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["event"] for r in rows], [
            "trial_start", "command", "search_start", "search_found", "intervention", "trial_end",
        ])
        self.assertEqual(rows[1]["value"], "bottle")
        self.assertEqual(rows[3]["time_s"], "20.000000000")

        scored = subprocess.run([
            sys.executable, str(ROOT / "compute_metrics.py"),
            str(ROOT / "examples" / "run_sheet.csv"), str(events),
        ], text=True, capture_output=True)
        self.assertEqual(scored.returncode, 0, scored.stderr)
        trial = json.loads(scored.stdout)["runs"][0]
        self.assertEqual(trial["mission_time_s"], 46.0)
        self.assertEqual(trial["search_time_s"], 15.0)
        self.assertEqual(trial["interventions"], 1)
        self.assertTrue(trial["command_success"])

    def test_annotated_abort_overrides_inferred_search_success(self):
        self.write_bag([(0, "/mission/state", "IDLE"), (5, "/mission/state", "SEARCH"),
                        (10, "/mission/state", "LOCALIZE"), (12, "/mission/state", "RETURN")])
        with self.annotations.open("a") as out:
            out.write("synthetic-full,12,search_aborted,wrong object\n")
        result = self.convert()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("search_aborted", result.stdout)
        self.assertNotIn("search_found", result.stdout)

    def test_failed_state_does_not_infer_search_exhaustion(self):
        self.write_bag([(0, "/mission/state", "IDLE"), (5, "/mission/state", "SEARCH"),
                        (10, "/mission/state", "FAILED")])
        self.annotations.write_text(
            self.annotations.read_text().replace("48,trial_end,ARRIVED", "10,trial_end,FAILED")
        )
        result = self.convert()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("search_exhausted", result.stdout)

    def test_invalid_safety_message_fails_without_partial_csv(self):
        self.write_bag([(0, "/mission/state", "IDLE"), (3, "/safety/intervention", "{}")])
        result = self.convert()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
