import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT / "examples" / "approach_trials.csv"


def execute(sheet):
    return subprocess.run(
        [sys.executable, str(ROOT / "score_approaches.py"), str(sheet)],
        capture_output=True,
        text=True,
    )


def rewrite(filename, change):
    with EXAMPLE.open(newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        rows = list(reader)
    change(rows)
    with filename.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class ApproachTests(unittest.TestCase):
    def report(self, sheet):
        result = execute(sheet)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_paired_results(self):
        result = self.report(EXAMPLE)
        baseline = result["by_config"]["synthetic-baseline"]
        optimized = result["by_config"]["synthetic-optimized"]
        for key in ("target_selection", "navigation_success", "collision_rate"):
            self.assertEqual(baseline[key]["observed"], 2)
            self.assertEqual(baseline[key]["rate"], 0.5)
        self.assertEqual(optimized["navigation_success"]["passed"], 2)
        self.assertEqual(optimized["navigation_success"]["missing"], 0)
        self.assertEqual(baseline["interventions_per_trial"]["mean"], 1.5)
        self.assertAlmostEqual(baseline["interventions_per_metre"]["rate"], 3 / 3.8)
        comparison, = result["paired_comparisons"]
        self.assertEqual(comparison["both_observed"], 2)
        self.assertEqual(comparison["mcnemar_exact_p"], 1.0)
        victories = {comparison["left"]: comparison["left_only_success"],
                     comparison["right"]: comparison["right_only_success"]}
        self.assertEqual(victories, {"synthetic-baseline": 0, "synthetic-optimized": 1})

    def test_missing_first_object_removed_from_paired_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "missing.csv"
            rewrite(sheet, lambda rows: rows[0].update(first_object=""))
            result = self.report(sheet)
        baseline = result["by_config"]["synthetic-baseline"]
        self.assertEqual(baseline["target_selection"]["missing"], 1)
        self.assertEqual(baseline["navigation_success"]["observed"], 1)
        self.assertEqual(result["paired_comparisons"][0]["both_observed"], 1)

    def test_timeout_and_no_object_are_observed_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "timeout.csv"
            rewrite(sheet, lambda rows: rows[0].update(
                elapsed_s="45", first_object="NONE", travelled_m="0", interventions="0",
                end_reason="timeout"))
            summary = self.report(sheet)["by_config"]["synthetic-baseline"]
        self.assertEqual(summary["target_selection"]["passed"], 0)
        self.assertEqual(summary["navigation_success"]["passed"], 0)
        self.assertEqual(summary["navigation_success"]["observed"], 2)

    def test_safety_rate_distinguishes_zero_from_missing_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "incomplete.csv"
            rewrite(sheet, lambda rows: rows[0].update(interventions=""))
            baseline = self.report(sheet)["by_config"]["synthetic-baseline"]
        self.assertEqual(baseline["safety_intervention_rate"]["missing"], 1)
        self.assertEqual(baseline["safety_intervention_rate"]["observed"], 1)
        self.assertEqual(baseline["safety_intervention_rate"]["rate"], 1.0)

    def test_passing_target_without_stopping_fails_navigation(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "drove_past.csv"
            rewrite(sheet, lambda rows: rows[0].update(elapsed_s="45", end_reason="timeout"))
            summary = self.report(sheet)["by_config"]["synthetic-baseline"]
        self.assertEqual(summary["target_selection"]["passed"], 1)
        self.assertEqual(summary["navigation_success"]["passed"], 0)

    def test_first_target_followed_by_wrong_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "wrong_stop.csv"
            rewrite(sheet, lambda rows: rows[0].update(end_reason="wrong_stop"))
            summary = self.report(sheet)["by_config"]["synthetic-baseline"]
        self.assertEqual(summary["target_selection"]["passed"], 1)
        self.assertEqual(summary["navigation_success"]["passed"], 0)

    def test_duplicate_pair_in_configuration_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "duplicate.csv"
            rewrite(sheet, lambda rows: rows.append(rows[0]))
            result = execute(sheet)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip())


if __name__ == "__main__":
    unittest.main()
