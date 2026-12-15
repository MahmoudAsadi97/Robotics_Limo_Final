"""Regression cases for scientific pairing and evidence preservation."""
import json
from pathlib import Path
import tempfile
import unittest

from compare_lelan_blocks import compare
from lelan_baseline import bearing


class ComparisonTests(unittest.TestCase):
    def write_block(self, root, name, precision, delta=0.0, prompt="chair", times=(10.0, 20.0)):
        path = root / name
        path.mkdir()
        summary = dict(scope="model-only", precision=precision, cases_sha256="cases",
                       weights_sha256="weights", runs=len(times), peak_torch_allocated_mb=10,
                       bearing_matches=1)
        row = dict(scene="1", mirrored=False, image_sha256="image", prompt=prompt,
                   expected="left", predicted="left", actions=[[0.2, 0.1 + delta]] * 24)
        for file, value in (("summary", summary), ("predictions", [row]), ("latencies_ms", times)):
            (path / (file + ".json")).write_text(json.dumps(value))

    def test_comparison_retains_device_units_and_counts_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_block(root, "A", "fp32")
            self.write_block(root, "B", "amp-fp16", delta=-0.005)
            amp, fp32 = compare(root)
            self.assertEqual(amp["agreement_per_block"], 1)
            self.assertAlmostEqual(amp["first_angular_mae_rad_s"], 0.005)
            self.assertEqual(amp["max_abs_linear_delta_m_s"], 0)
            self.assertEqual(fp32["latency_mean_ms"], 15)

    def test_refuses_unmatched_prompt_or_invalid_durations(self):
        for prompt, times in (("cup", [1.0, 2.0]), ("chair", [float("nan")])):
            with self.subTest(prompt=prompt), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.write_block(root, "A", "fp32")
                self.write_block(root, "B", "amp-fp16", prompt=prompt, times=times)
                with self.assertRaises(ValueError):
                    compare(root)

    def test_dead_band_boundary(self):
        self.assertEqual([bearing(x) for x in (-0.011, -0.01, 0.01, 0.011)],
                         ["right", "straight", "straight", "left"])
