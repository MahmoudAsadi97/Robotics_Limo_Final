"""Recompute the paired memory and cache-timing study from fresh-process block records."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code/edge_benchmark"))
from bench import summarize


def read(path):
    return json.loads(path.read_text())


def report(experiment):
    export = read(experiment / "text-eager-manifest.json")
    arms = {}
    conditions = set()
    for label, mode, digest in (("legacy", "checkpoint", export["source_sha256"]),
                                ("compact", "clip-text-v1", export["artifact_sha256"])):
        peaks = []
        reserved = []
        latencies = {k: [] for k in ("hit", "miss")}
        block_means = {k: [] for k in latencies}
        for repeat in ("a", "b"):
            path = experiment / f"{label}-locked-{repeat}"
            memory = read(path / "summary.json")
            conditions.add((memory["engine_sha256"], memory["engine_bytes"], memory["case_file_sha256"],
                            memory["reference_sha256"], memory["cases"], memory["torch"], memory["tensorrt"]))
            if (not memory["passed"] or memory["text_format"] != mode or memory["source_sha256"] != digest or
                    memory["trt_allocations_remaining"] or memory["allocator_errors"] or memory["resize_requests"]):
                raise ValueError(f"{path}: memory or parity verification failed")
            peaks.append(max(s["torch_peak_allocated"] for s in memory["snapshots"]))
            reserved.append(max(s["torch_peak_reserved"] for s in memory["snapshots"]))
            timing_path = experiment / f"timing-{mode}-{repeat}"
            timed = read(timing_path / "summary.json")
            if (timed["text_source_sha256"], timed["engine_sha256"], timed["cases_sha256"]) != (
                    digest, memory["engine_sha256"], memory["case_file_sha256"]):
                raise ValueError(f"{timing_path}: measured inputs or model changed")
            rows = read(timing_path / "predictions.json")
            verification = read(path / "predictions.json")
            if ([r["actions"] for r in rows] != [r["actions"] for r in verification]
                    or [r["cache_hit"] for r in rows] != [r["cache_hit"] for r in verification]):
                raise ValueError("unprofiled runtime differs from memory-profiled runtime")
            plan = read(timing_path / "cache-latencies.json")
            if (plan["warmup_cycles"], plan["timed_cycles"], len(rows), len(plan["raw"])) != (2, 10, 8, 80):
                raise ValueError("incomplete or incompatible timing schedule")
            by_mode = {k: [] for k in latencies}
            for i, row in enumerate(plan["raw"]):
                cycle, case = divmod(i, len(rows))
                if (row["cycle"], row["case"], row["cache_hit"]) != (cycle, case, rows[case]["cache_hit"]):
                    raise ValueError("cache order or case differs")
                if not 0 < row["latency_ms"] < float("inf"):
                    raise ValueError("invalid timed sample")
                by_mode["hit" if row["cache_hit"] else "miss"].append(row["latency_ms"])
            for key, block in by_mode.items():
                latencies[key].extend(block)
                block_means[key].append(summarize(block)["latency_mean_ms"])
        arms[label] = dict(text_source_sha256=digest, model_files_bytes=memory["source_bytes"] + memory["engine_bytes"],
                           peak_allocated_bytes=peaks, peak_reserved_bytes=reserved,
                           timing={k: dict(calls=len(v), block_means_ms=block_means[k], **summarize(v))
                                   for k, v in latencies.items()})
    if len(conditions) != 1:
        raise ValueError("different engine, source, versions or measurement cases across arms")
    old, new = arms["legacy"], arms["compact"]
    return dict(arms=arms, peak_bytes_saved=max(old["peak_allocated_bytes"]) - max(new["peak_allocated_bytes"]),
                model_file_bytes_saved=old["model_files_bytes"] - new["model_files_bytes"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("experiment", type=Path)
    print(json.dumps(report(p.parse_args().experiment), indent=2, allow_nan=False))
