"""Offline LeLaN inference from a decoded RGB image and a target instruction."""
import argparse
from pathlib import Path
import time
from threading import Lock

from bench import summarize
from lelan_baseline import bearing, load_policy, process_observation, save, sha256_file
from lelan_edge import read_cases
from lelan_trt import TrtHead


class HybridPolicy:
    """Single-stream, batch-one model. Outputs a CPU horizon in m/s and rad/s."""

    def __init__(self, checkpoint, checkpoint_hash, engine, engine_hash, *,
                 text_format="checkpoint", gpu_allocator=None):
        if sha256_file(checkpoint) != checkpoint_hash or sha256_file(engine) != engine_hash:
            raise ValueError("model digest differs")
        if text_format == "checkpoint":
            self.encode_text = load_policy(checkpoint).text_encoder.cuda().eval().encode_text
        elif text_format == "clip-text-v1":
            from lelan_text import load_text_artifact
            self.encode_text = load_text_artifact(checkpoint).cuda().eval()
        else:
            raise ValueError("unknown text encoder format")
        self.head = TrtHead(engine, gpu_allocator=gpu_allocator)
        self._predict_lock = Lock()
        self.prompt = None
        self.embedding = None

    def predict(self, rgb, prompt):
        import clip
        import torch

        if rgb.mode != "RGB" or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("a decoded RGB image and nonempty text instruction are required")
        # One TRT context, output buffer and prompt cache belong to this stream.
        # The blocking CPU copy finishes before the next caller reuses the buffer.
        with self._predict_lock, torch.cuda.stream(self.head.stream), torch.inference_mode():
            device = self.head.stream.device
            if prompt != self.prompt:
                self.embedding = self.encode_text(clip.tokenize([prompt]).to(device)).float()
                self.prompt = prompt
            features = process_observation(rgb).to(device), self.embedding
            horizon = self.head.predict(features).cpu()[0]
        if horizon.shape != (24, 2) or not torch.isfinite(horizon).all():
            raise ValueError("invalid action horizon")
        return horizon


def time_cache(policy, samples, warmup_cycles, cycles, synchronize, clock=time.perf_counter_ns):
    """Time complete decoded-input cycles, retaining per-call prompt cache outcomes."""
    if warmup_cycles < 0 or cycles < 1 or not samples:
        raise ValueError("invalid warmup, sample count or timed cycles")
    observations = []
    for cycle in range(-warmup_cycles, cycles):
        for index, (rgb, prompt) in enumerate(samples):
            hit = prompt == policy.prompt
            synchronize()
            start = clock()
            policy.predict(rgb, prompt)
            synchronize()
            elapsed = (clock() - start) / 1e6
            if cycle >= 0:
                observations.append(dict(cycle=cycle, case=index, cache_hit=hit, latency_ms=elapsed))
    groups = {}
    for mode, condition in (("hit", True), ("miss", False)):
        times = [r["latency_ms"] for r in observations if r["cache_hit"] == condition]
        if times:
            groups[mode] = dict(calls=len(times), **summarize(times))
    return dict(warmup_cycles=warmup_cycles, timed_cycles=cycles, by_cache=groups,
                raw=observations, scope="decoded RGB and raw prompt to validated CPU action horizon")


def replay(args):
    import torch

    if args.warmup_cycles < 0 or args.timed_cycles < 0:
        raise ValueError("cycle counts must be nonnegative")
    args.out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    policy = HybridPolicy(args.checkpoint, args.checkpoint_sha256, args.engine, args.engine_sha256,
                          text_format=args.text_format)
    cases, samples = read_cases(args.inputs)
    rows = []
    for case, (rgb, prompt) in zip(cases, samples):
        cached = prompt == policy.prompt
        start = time.perf_counter_ns()
        horizon = policy.predict(rgb, prompt)
        elapsed_ms = (time.perf_counter_ns() - start) / 1e6
        rows.append(dict(**case, predicted=bearing(float(horizon[0, 1])), cache_hit=cached,
                         latency_ms=elapsed_ms, actions=horizon.tolist()))
    save(args.out / "predictions.json", rows)
    metadata = dict(cases=len(rows), precision="FP32 text / FP16-enabled TensorRT head",
                    text_source_sha256=args.checkpoint_sha256, text_format=args.text_format,
                    engine_sha256=args.engine_sha256, cases_sha256=sha256_file(args.inputs / "cases.json"),
                    cache_hits=sum(row["cache_hit"] for row in rows),
                    bearing_matches=sum(row["predicted"] == row["expected"] for row in rows))
    if args.text_format == "checkpoint":
        metadata["checkpoint_sha256"] = args.checkpoint_sha256
    save(args.out / "summary.json", metadata)
    if args.timed_cycles:
        report = time_cache(policy, samples, args.warmup_cycles, args.timed_cycles, torch.cuda.synchronize)
        save(args.out / "cache-latencies.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", "--text-source", type=Path, required=True)
    parser.add_argument("--text-format", choices=("checkpoint", "clip-text-v1"), default="checkpoint")
    parser.add_argument("--checkpoint-sha256", "--text-source-sha256", required=True)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--engine-sha256", required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--warmup-cycles", type=int, default=2)
    parser.add_argument("--timed-cycles", type=int, default=0)
    replay(parser.parse_args())
