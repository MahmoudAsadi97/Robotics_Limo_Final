"""Optional whole-system Jetson RAM and input-rail power sampling."""

import re
import subprocess
import threading


RAM = re.compile(r"\bRAM\s+(\d+)/\d+MB\b")
# Report only total input power. Other monitored rails can overlap.
INPUT_POWER = re.compile(r"\b(?:VDD_IN|POM_5V_IN)\s+(\d+)(?:mW)?/\d+(?:mW)?\b")


class JetsonTelemetry:
    """The first reading is the baseline. Subsequent readings cover the body.

    Start this context before loading the model to include its memory footprint.
    Read metrics after exit. A short run may finish between two samples.
    """

    interval_ms = 100
    startup_timeout_s = 2.0

    def __init__(self, enabled):
        self.enabled = enabled
        self.process = None
        self.reader = None
        self.ready = threading.Event()
        self.status = "disabled"
        self.baseline = None
        self.peak = None
        self.samples = 0
        self.power_samples = 0
        self.power_sum = 0

    def _read(self):
        try:
            for line in self.process.stdout:
                ram = RAM.search(line)
                if ram is None:
                    continue
                used = int(ram.group(1))
                if self.baseline is None:
                    self.baseline = used
                    self.ready.set()
                    continue
                self.samples += 1
                self.peak = used if self.peak is None else max(self.peak, used)
                power = INPUT_POWER.search(line)
                if power:
                    self.power_samples += 1
                    self.power_sum += int(power.group(1))
        finally:
            # Wake the caller if the tool exits before it produces any RAM data.
            self.ready.set()

    def __enter__(self):
        if not self.enabled:
            return self
        try:
            self.process = subprocess.Popen(
                ["tegrastats", "--interval", str(self.interval_ms)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                errors="replace",
            )
        except OSError:
            self.status = "unavailable"
            return self
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            ready = self.ready.wait(self.startup_timeout_s)
        except BaseException:
            self._stop()
            raise
        if ready and self.baseline is not None:
            self.status = "sampling"
        else:
            self.status = "no_baseline" if ready else "baseline_timeout"
            self._stop()
        return self

    def _stop(self):
        if self.process is None:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.reader.join()
        self.process.stdout.close()
        self.process = None

    def __exit__(self, exc_type, exc_value, traceback):
        if self.process is None:
            return
        early_exit = self.process.poll() is not None
        self._stop()
        if early_exit:
            self.status = "stopped_early"
        else:
            self.status = "ok" if self.samples else "no_run_samples"

    def metrics(self):
        # Suppress partial peaks if sampling never started or terminated early.
        valid = self.status == "ok"
        return {
            "peak_ram_mb": self.peak if valid else None,
            "baseline_ram_mb": self.baseline,
            "peak_minus_baseline_ram_mb": self.peak - self.baseline if valid else None,
            "mean_module_power_mw": (
                self.power_sum / self.samples
                if valid and self.power_samples == self.samples else None
            ),
            "tegrastats_samples": self.samples if self.baseline is not None else None,
            "tegrastats_interval_ms": self.interval_ms if self.enabled else None,
            "telemetry_status": self.status,
        }
