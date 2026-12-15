import os
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from telemetry import JetsonTelemetry


class TelemetryTests(unittest.TestCase):
    def install_fake(self, directory, body):
        script = Path(directory) / "tegrastats"
        script.write_text("#!/usr/bin/env python3\n" + textwrap.dedent(body))
        script.chmod(0o755)
        return patch.dict(os.environ, {"PATH": directory + os.pathsep + os.environ["PATH"]})

    def test_disabled_does_not_invoke_tool(self):
        with patch("subprocess.Popen", side_effect=AssertionError), JetsonTelemetry(False) as sampler:
            pass
        self.assertEqual(sampler.metrics()["telemetry_status"], "disabled")
        self.assertIsNone(sampler.metrics()["peak_ram_mb"])

    def test_unavailable(self):
        with patch.dict(os.environ, {"PATH": ""}), JetsonTelemetry(True) as sampler:
            pass
        self.assertEqual(sampler.metrics()["telemetry_status"], "unavailable")
        self.assertIsNone(sampler.metrics()["tegrastats_samples"])

    def test_samples_and_teardown(self):
        with tempfile.TemporaryDirectory() as work:
            with self.install_fake(work, """
                import time
                print('RAM 2600/7800MB VDD_IN 4200mW/4000mW', flush=True)
                print('RAM 3200/7800MB VDD_IN 4000mW/4100mW', flush=True)
                print('RAM 3000/7800MB POM_5V_IN 5000/4500', flush=True)
                time.sleep(20)
            """), JetsonTelemetry(True) as sampler:
                process = sampler.process
                end = time.monotonic() + 2
                while sampler.samples < 2 and time.monotonic() < end:
                    time.sleep(0.01)
            self.assertIsNotNone(process.poll())
            self.assertFalse(sampler.reader.is_alive())
        data = sampler.metrics()
        self.assertEqual(data["peak_ram_mb"], 3200)
        self.assertEqual(data["baseline_ram_mb"], 2600)
        self.assertEqual(data["peak_minus_baseline_ram_mb"], 600)
        self.assertEqual(data["mean_module_power_mw"], 4500)
        self.assertEqual(data["tegrastats_samples"], 2)

    def test_process_ends_during_run_discards_partial_peak(self):
        with tempfile.TemporaryDirectory() as work:
            with self.install_fake(work, """
                print("RAM 800/1000MB", flush=True)
                print("RAM 850/1000MB", flush=True)
            """), JetsonTelemetry(True) as sampler:
                sampler.process.wait(timeout=2)
        self.assertEqual(sampler.metrics()["telemetry_status"], "stopped_early")
        self.assertIsNone(sampler.metrics()["peak_ram_mb"])
        self.assertIsNone(sampler.metrics()["mean_module_power_mw"])

    def test_short_run_yields_missing_peak(self):
        with tempfile.TemporaryDirectory() as work:
            with self.install_fake(work, """
                import time
                print("RAM 800/1000MB", flush=True)
                time.sleep(20)
            """), JetsonTelemetry(True) as sampler:
                pass
        self.assertEqual(sampler.metrics()["telemetry_status"], "no_run_samples")
        self.assertIsNone(sampler.metrics()["peak_ram_mb"])

    def test_tool_exits_without_ram(self):
        with tempfile.TemporaryDirectory() as work:
            with self.install_fake(work, "print('unsupported target')"), JetsonTelemetry(True) as sampler:
                pass
        self.assertEqual(sampler.metrics()["telemetry_status"], "no_baseline")
        self.assertIsNone(sampler.metrics()["baseline_ram_mb"])

    def test_timeout_cleans_up_process(self):
        with tempfile.TemporaryDirectory() as work:
            with self.install_fake(work, "import time; time.sleep(20)"):
                sampler = JetsonTelemetry(True)
                sampler.startup_timeout_s = 0.1
                with sampler:
                    pass
        self.assertEqual(sampler.metrics()["telemetry_status"], "baseline_timeout")
        self.assertFalse(sampler.reader.is_alive())


if __name__ == "__main__":
    unittest.main()
