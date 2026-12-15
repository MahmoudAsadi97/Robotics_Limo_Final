#!/usr/bin/env python3
"""Single-stream offline inference benchmark for local model adapters."""
import argparse
import csv
import hashlib
import importlib
import math
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from telemetry import JetsonTelemetry


DEFAULT_ADAPTERS = {
    "yolo": "yolo_adapter:load",
    "moonshine": "moonshine_adapter:create_adapter",
    "lightnav": "lightnav_adapter:load",
}


class SmokeAdapter:
    """A fixed dot product for exercising the timing and CSV path."""
    extensions = (".txt",)

    def prepare(self, path):
        features = tuple(map(float, path.read_text().split()))
        if len(features) != 3:
            raise ValueError("smoke input must contain three numbers: {}".format(path))
        return features

    def predict(self, sample):
        a, b, c = sample
        return 0.2 * a + 0.5 * b - 0.3 * c

    def synchronize(self):
        pass


def percentile(sorted_samples, fraction):
    """Linearly interpolate the observations around rank fraction * (n - 1)."""
    rank = fraction * (len(sorted_samples) - 1)
    lo, hi = math.floor(rank), math.ceil(rank)
    return sorted_samples[lo] + (rank - lo) * (sorted_samples[hi] - sorted_samples[lo])


def measure(adapter, samples, warmup, runs, clock=time.perf_counter_ns):
    """Return one synchronized latency in milliseconds per timed prediction."""
    for i in range(warmup):
        adapter.predict(samples[i % len(samples)])
        adapter.synchronize()

    latencies = []
    for i in range(runs):
        sample = samples[i % len(samples)]
        adapter.synchronize()
        start = clock()
        adapter.predict(sample)
        adapter.synchronize()
        latencies.append((clock() - start) / 1e6)
    return latencies


def summarize(latencies):
    ordered = sorted(latencies)
    mean = statistics.mean(ordered)
    if mean <= 0:
        raise ValueError("mean duration is zero; use a higher resolution clock")
    return {
        "latency_mean_ms": mean,
        "latency_median_ms": statistics.median(ordered),
        "latency_p90_ms": percentile(ordered, 0.90),
        "latency_p95_ms": percentile(ordered, 0.95),
        "latency_p99_ms": percentile(ordered, 0.99),
        "latency_std_ms": statistics.pstdev(ordered),
        "hz": 1000 / mean,
    }


def select_inputs(directory, extensions):
    if not directory.is_dir():
        raise ValueError("expected an input directory: {}".format(directory))
    extensions = tuple(ext.lower() for ext in extensions)
    paths = sorted(p for p in directory.rglob("*")
                   if p.is_file() and (not extensions or p.suffix.lower() in extensions))
    if not paths:
        raise ValueError("no matching input files in {}".format(directory))
    return paths


def input_fingerprint(directory, paths):
    """Include relative filenames, order and contents; independent of mount point."""
    fingerprint = hashlib.sha256()
    for path in paths:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        fingerprint.update(path.relative_to(directory).as_posix().encode() + b"\0")
        fingerprint.update(digest.digest())
    return fingerprint.hexdigest()


def make_adapter(args):
    if args.kind == "smoke":
        return SmokeAdapter()
    module, separator, name = args.adapter.partition(":")
    if not (module and separator and name):
        raise ValueError("--adapter expects module:factory")
    factory = getattr(importlib.import_module(module), name)
    return factory(model=args.model, device=args.device, scope=args.scope)


def model_size_mb(path):
    if path is None:
        return None
    if path.is_file():
        return path.stat().st_size / 1e6
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def process_peak_rss_mb():
    """Lifetime high-water mark. Linux reports KiB, macOS reports bytes."""
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss * (1024 if sys.platform.startswith("linux") else 1) / 1e6
    return None


def write_csv(path, row):
    """Serialize concurrent Linux runs, including header creation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", newline="", encoding="utf-8") as stream:
        if os.name == "posix":
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        existing = next(csv.reader(stream), None)
        if existing is not None and existing != list(row):
            raise ValueError("CSV schema differs; choose another --output: {}".format(path))
        stream.seek(0, os.SEEK_END)
        writer = csv.DictWriter(stream, row.keys())
        if existing is None:
            writer.writeheader()
        writer.writerow(row)
        stream.flush()


def build_parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind", default="smoke", help="e.g. smoke, yolo, moonshine, lightnav, lelan")
    p.add_argument("--adapter", help="importable module:factory for the model")
    p.add_argument("--model", type=Path, help="local model artifact or directory")
    p.add_argument("--inputs", type=Path, help="root directory of fixed input files")
    p.add_argument("--device", default="cpu")
    p.add_argument("--hardware", help="machine model or run environment")
    p.add_argument("--scope", choices=("model-only", "end-to-end"), default="end-to-end")
    p.add_argument("--config", help="version and precision label for comparing runs")
    p.add_argument("--power-mode", help="observed device power mode")
    p.add_argument("--warmup", type=int, default=50)
    p.add_argument("--runs", type=int, default=1000)
    p.add_argument("--tegrastats", action="store_true", help="sample Jetson system RAM and power")
    p.add_argument("--output", type=Path, default=Path("results/bench.csv"))
    return p


def run(args):
    if args.runs < 1 or args.warmup < 0:
        raise ValueError("--runs must be positive and --warmup nonnegative")
    if args.kind == "smoke":
        if args.model is not None or args.adapter or args.device != "cpu":
            raise ValueError("smoke uses the built-in CPU adapter and weights")
        directory = args.inputs or Path(__file__).with_name("smoke_inputs")
    else:
        args.adapter = args.adapter or DEFAULT_ADAPTERS.get(args.kind)
        if not (args.model and args.model.exists() and args.inputs and args.adapter):
            raise ValueError("supply --adapter, a local --model and --inputs for model runs")
        directory = args.inputs

    with JetsonTelemetry(enabled=args.tegrastats) as telemetry:
        adapter = make_adapter(args)
        paths = select_inputs(directory, getattr(adapter, "extensions", ()))
        digest = input_fingerprint(directory, paths)
        samples = [adapter.prepare(path) for path in paths]
        latencies = measure(adapter, samples, args.warmup, args.runs)

    row = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "kind": args.kind, "config": args.config or args.kind, "device": args.device,
        "hardware": args.hardware, "arch": platform.machine(), "scope": args.scope,
        "adapter": args.adapter or "builtin:smoke", "model": args.model,
        "model_size_mb": model_size_mb(args.model), "power_mode": args.power_mode,
        "input_count": len(paths), "inputs_sha256": digest, "warmup": args.warmup,
        "runs": args.runs, **summarize(latencies), "process_peak_rss_mb": process_peak_rss_mb(),
        **telemetry.metrics(),
    }
    write_csv(args.output, row)
    return row


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        row = run(args)
    except (OSError, RuntimeError, ValueError, ImportError, AttributeError) as exc:
        parser.exit(2, "benchmark failed: {}\n".format(exc))
    print("{}: {} timed predictions, p95 {:.4f} ms, {:.2f} Hz -> {}".format(
        row["config"], row["runs"], row["latency_p95_ms"], row["hz"], args.output))


if __name__ == "__main__":
    main()
