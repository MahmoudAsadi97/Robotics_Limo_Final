"""Regression tests for the benchmark and its public CLI."""
import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import bench


class TestTiming(unittest.TestCase):
    def test_preload_order_restarts_after_warmup_and_gpu_sync_is_timed(self):
        events = []

        class FakeAdapter:
            def synchronize(self):
                events.append("sync")

            def predict(self, sample):
                events.append(sample)

        timestamps = iter([1000, 1001000, 2001000, 5001000])

        def clock():
            events.append("time")
            return next(timestamps)

        self.assertEqual(bench.measure(FakeAdapter(), ["a", "b"], 1, 2, clock),
                         [1.0, 3.0])
        self.assertEqual(events, ["a", "sync", "sync", "time", "a", "sync", "time",
                                  "sync", "time", "b", "sync", "time"])

    def test_statistics_and_single_sample(self):
        row = bench.summarize([4, 1, 2, 1])
        self.assertEqual(row["latency_mean_ms"], 2)
        self.assertEqual(row["latency_median_ms"], 1.5)
        self.assertAlmostEqual(row["latency_p95_ms"], 3.7)
        self.assertEqual(row["hz"], 500)
        one = bench.summarize([10])
        self.assertEqual(one["latency_p99_ms"], 10)
        self.assertEqual(one["latency_std_ms"], 0)

    def test_stable_input_order_content_and_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("b.TXT", "ignored.png", "a.txt"):
                (root / name).write_text(name)
            paths = bench.select_inputs(root, (".txt",))
            self.assertEqual([p.name for p in paths], ["a.txt", "b.TXT"])
            previous = bench.input_fingerprint(root, paths)
            paths[1].write_text("different")
            self.assertNotEqual(previous, bench.input_fingerprint(root, paths))


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "summary.csv"

    def run_cli(self, *args, check=True):
        env = dict(os.environ, PYTHONPATH=self.temp.name)
        return subprocess.run([sys.executable, bench.__file__, "--runs", "4", "--warmup", "1",
                               "--output", str(self.output), *map(str, args)],
                              env=env, cwd=self.root, capture_output=True, text=True, check=check)

    def read_rows(self):
        with self.output.open() as stream:
            return list(csv.DictReader(stream))

    def test_smoke_appends_one_row_per_run(self):
        self.run_cli()
        self.run_cli()
        rows = self.read_rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["input_count"], "2")
        self.assertEqual(rows[0]["inputs_sha256"], rows[1]["inputs_sha256"])
        self.assertEqual(rows[0]["peak_ram_mb"], "")
        self.assertGreater(float(rows[0]["latency_median_ms"]), 0)

    def test_external_adapter_and_failure_before_writing(self):
        (self.root / "fake.py").write_text("""
class Adapter:
    extensions = ('.bin',)
    def prepare(self, path): return path.read_bytes()
    def predict(self, data): return len(data)
    def synchronize(self): pass

def create(*, model, device, scope):
    assert model.name == 'weights' and device == 'cpu' and scope == 'model-only'
    return Adapter()
""")
        (self.root / "weights").write_text("1234")
        (self.root / "sample.bin").write_bytes(b"abc")
        self.run_cli("--kind", "lelan", "--scope", "model-only", "--model", "weights",
                     "--inputs", self.root, "--adapter", "fake:create")
        row, = self.read_rows()
        self.assertEqual(row["input_count"], "1")
        self.assertEqual(float(row["model_size_mb"]), 0.000004)
        self.assertNotEqual(self.run_cli("--runs", "0", check=False).returncode, 0)
        self.assertEqual(self.read_rows(), [row])

    def test_mismatched_header_is_preserved(self):
        self.output.write_text("unrelated\n123\n")
        result = self.run_cli(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CSV schema differs", result.stderr)
        self.assertEqual(self.output.read_text(), "unrelated\n123\n")


if __name__ == "__main__":
    unittest.main()
