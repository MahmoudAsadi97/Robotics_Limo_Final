"""Summarize repeated Jetson runs and verify all predictions used in comparisons."""
import argparse
import json
import math
from pathlib import Path

from bench import summarize


def load(path):
    return json.loads(path.read_text())


def compare(root):
    groups = {}
    anchor = None
    for block in sorted(root.iterdir()):
        summary = load(block / "summary.json")
        predictions = load(block / "predictions.json")
        if "runtime" in summary:
            # Both backends replay the same exported input/reference bundle but
            # the serialized TensorRT plan and PyTorch checkpoint have different digests.
            precision = {"torch": "fp32", "trt": "tensorrt-fp16"}[summary["runtime"]]
            source = (summary["reference_sha256"], "cached-language")
            image_key = "rgb_sha256"
        else:
            precision = summary["precision"]
            source = (summary["cases_sha256"], summary["weights_sha256"])
            image_key = "image_sha256"
        key = (summary["scope"], precision)
        identity = [(r["scene"], r["mirrored"], r[image_key], r["prompt"], r["expected"])
                    for r in predictions]
        if anchor is None:
            anchor = (source, identity)
        if anchor != (source, identity) or not predictions:
            raise ValueError(f"{block.name}: comparison needs identical nonempty input cases and source")
        latencies = load(block / "latencies_ms.json")
        if len(latencies) != summary["runs"] or any(not math.isfinite(t) or t <= 0 for t in latencies):
            raise ValueError(f"{block.name}: invalid timing record")
        groups.setdefault(key, []).append((block.name, summary, predictions, latencies))
    output = []
    for (scope, precision), blocks in sorted(groups.items()):
        ref = groups[(scope, "fp32")][0][2]
        max_deltas = [0., 0.]
        first_deltas = [[], []]
        cosines = []
        same = 0
        all_times = []
        for _, _, rows, times in blocks:
            all_times.extend(times)
            for i, row in enumerate(rows):
                same += row["predicted"] == ref[i]["predicted"]
                actions = row["actions"]
                if len(actions) != 24 or any(len(pair) != 2 for pair in actions):
                    raise ValueError("unexpected action horizon")
                flat = [value for pair in actions for value in pair]
                reference = [value for pair in ref[i]["actions"] for value in pair]
                norm = math.sqrt(sum(x * x for x in flat) * sum(y * y for y in reference))
                if norm:
                    cosines.append(sum(x * y for x, y in zip(flat, reference)) / norm)
                for j in (0, 1):
                    first_deltas[j].append(abs(actions[0][j] - ref[i]["actions"][0][j]))
                for step, pair in enumerate(actions):
                    for j, value in enumerate(pair):
                        if not math.isfinite(value):
                            raise ValueError("nonfinite action")
                        max_deltas[j] = max(max_deltas[j], abs(value - ref[i]["actions"][step][j]))
        output.append(dict(scope=scope, precision=precision,
                           blocks=[b[0] for b in blocks], total_calls=len(all_times),
                           case_count=len(ref), agreement_per_block=same / len(blocks),
                           max_abs_linear_delta_m_s=max_deltas[0], max_abs_angular_delta_rad_s=max_deltas[1],
                           first_linear_mae_m_s=sum(first_deltas[0]) / len(first_deltas[0]),
                           first_angular_mae_rad_s=sum(first_deltas[1]) / len(first_deltas[1]),
                           min_horizon_cosine=min(cosines) if cosines else None,
                           peak_torch_allocated_mb=max((b[1]["peak_torch_allocated_mb"] for b in blocks
                                                        if "peak_torch_allocated_mb" in b[1]), default=None),
                           bearing_matches_per_block=[b[1]["bearing_matches"] for b in blocks],
                           **summarize(all_times)))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blocks", type=Path, help="directory containing matched timing blocks only")
    args = parser.parse_args()
    print(json.dumps(compare(args.blocks), indent=2, allow_nan=False))
