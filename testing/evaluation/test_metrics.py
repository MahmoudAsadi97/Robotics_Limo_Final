import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"


def run_cli(sheet, events):
    return subprocess.run(
        [sys.executable, str(ROOT / "compute_metrics.py"), str(sheet), str(events)],
        capture_output=True,
        text=True,
    )


def change_cell(source, destination, match, changes):
    with source.open(newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        rows = list(reader)
    edited = 0
    for row in rows:
        if all(row[k] == v for k, v in match.items()):
            row.update(changes)
            edited += 1
    assert edited == 1
    with destination.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class MissionMetricsTests(unittest.TestCase):
    sheet = EXAMPLES / "run_sheet.csv"
    events = EXAMPLES / "events.csv"

    def report(self, sheet, events):
        result = run_cli(sheet, events)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertIn("synthetic", report["by_config"])
        return {r["run_id"]: r for r in report["runs"]}

    def test_successful_full_mission(self):
        run = self.report(self.sheet, self.events)["synthetic-full"]
        self.assertTrue(run["command_success"])
        self.assertTrue(run["search_success"])
        self.assertTrue(run["guide_success"])
        self.assertAlmostEqual(run["localization_error_m"], 0.20)
        self.assertAlmostEqual(run["return_error_m"], 0.10)
        self.assertAlmostEqual(run["final_distance_m"], 0.30)
        self.assertEqual(run["search_time_s"], 15.0)
        self.assertEqual(run["mission_time_s"], 46.0)
        self.assertEqual(run["interventions"], 1)

    def test_absent_target_is_a_correct_search_outcome(self):
        run = self.report(self.sheet, self.events)["synthetic-absent"]
        self.assertTrue(run["search_success"])
        self.assertIsNone(run["guide_success"])
        self.assertIsNone(run["final_distance_m"])
        self.assertEqual(run["search_time_s"], 91.0)
        self.assertEqual(run["mission_time_s"], 116.0)
        self.assertEqual(run["interventions"], 0)

    def test_keep_up_measures_both_stops(self):
        run = self.report(self.sheet, self.events)["synthetic-keep"]
        self.assertTrue(run["guide_success"])
        stops = run["keep_up_stop_times_s"]
        self.assertEqual(len(stops), 2)
        self.assertAlmostEqual(stops[0], 1.4)
        self.assertAlmostEqual(stops[1], 2.0)

    def test_missing_tape_measurement_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.csv"
            change_cell(self.sheet, sheet, {"run_id": "synthetic-full"},
                        {"estimated_x": "", "estimated_y": ""})
            run = self.report(sheet, self.events)["synthetic-full"]
        self.assertIsNone(run["localization_error_m"])

    def test_incomplete_safety_log_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.csv"
            change_cell(self.sheet, sheet, {"run_id": "synthetic-absent"},
                        {"safety_log_complete": "0"})
            run = self.report(sheet, self.events)["synthetic-absent"]
        self.assertIsNone(run["interventions"])

    def test_unmatched_follow_loss_is_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp) / "events.csv"
            with self.events.open(newline="") as src, events.open("w", newline="") as dst:
                reader, writer = csv.reader(src), csv.writer(dst)
                for row in reader:
                    if row[:3] != ["synthetic-keep", "47", "robot_stopped"]:
                        writer.writerow(row)
            run = self.report(self.sheet, events)["synthetic-keep"]
        self.assertEqual(len(run["keep_up_stop_times_s"]), 2)
        self.assertIsNone(run["keep_up_stop_times_s"][1])

    def test_summary_separates_present_and_absent_targets(self):
        result = run_cli(self.sheet, self.events)
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)["by_config"]["synthetic"]
        self.assertEqual(summary["present_search_success"]["observed"], 2)
        self.assertEqual(summary["absent_mission_success"]["passed"], 1)
        self.assertEqual(summary["keep_up_logged_episodes"], 2)
        self.assertEqual(summary["guide_success"]["rate"], 1)
        low, high = summary["guide_success"]["wilson95"]
        self.assertAlmostEqual(low, 0.34238, places=4)
        self.assertAlmostEqual(high, 1.0)

    def test_navigation_abort_is_not_correct_absent_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp) / "events.csv"
            change_cell(self.events, events, {"run_id": "synthetic-absent", "event": "search_exhausted"},
                        {"event": "search_aborted", "value": "blocked"})
            run = self.report(self.sheet, events)["synthetic-absent"]
        self.assertFalse(run["search_success"])
        self.assertFalse(run["absent_mission_success"])

    def test_out_of_order_time_and_orphan_run_rejected(self):
        for changes in ({"time_s": "1"}, {"run_id": "unregistered-run"}):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as tmp:
                events = Path(tmp) / "events.csv"
                change_cell(self.events, events,
                            {"run_id": "synthetic-full", "event": "search_start"}, changes)
                result = run_cli(self.sheet, events)
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(result.stderr.strip())


if __name__ == "__main__":
    unittest.main()
