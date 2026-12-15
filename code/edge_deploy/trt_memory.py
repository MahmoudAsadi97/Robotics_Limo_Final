"""Measure reachable Jetson allocator peaks while replaying the LeLaN hybrid policy."""
import argparse
import gc
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edge_benchmark"))
from lelan_baseline import bearing, sha256_file
from lelan_edge import read_cases
from lelan_hybrid import HybridPolicy


def tracked_allocator(trt, torch):
    class Allocator(trt.IGpuAllocator):
        def __init__(self):
            super().__init__()
            self._lock = threading.Lock()
            self.sizes = {}
            self.current = self.peak = self.calls = self.resize_requests = 0
            self.errors = []

        def allocate(self, size, alignment, flags):
            with self._lock:
                if size == 0:
                    return 0
                try:
                    ptr = torch.cuda.caching_allocator_alloc(size)
                    if alignment and ptr % alignment:
                        torch.cuda.caching_allocator_delete(ptr)
                        raise RuntimeError("allocation does not satisfy TensorRT alignment")
                    if ptr in self.sizes:
                        raise RuntimeError("allocator returned an already-live address")
                    self.sizes[ptr] = size
                    self.current += size
                    self.peak = max(self.current, self.peak)
                    self.calls += 1
                    return ptr
                except Exception as error:
                    self.errors.append(str(error))
                    return 0

        def deallocate(self, ptr):
            with self._lock:
                if not ptr:
                    return True
                try:
                    size = self.sizes[ptr]
                    torch.cuda.caching_allocator_delete(ptr)
                    del self.sizes[ptr]
                    self.current -= size
                    return True
                except Exception as error:
                    self.errors.append(str(error))
                    return False

        def free(self, ptr):
            self.deallocate(ptr)

        def reallocate(self, ptr, alignment, new_size):
            with self._lock:
                # TensorRT permits returning null while leaving the old allocation intact.
                self.resize_requests += 1
                return 0

    return Allocator()


def profile(args):
    import numpy as np
    import tensorrt as trt
    import torch

    if sha256_file(args.reference) != args.reference_sha256:
        raise ValueError("unexpected frozen hybrid reference")
    cases, samples = read_cases(args.inputs)
    reference = json.loads(args.reference.read_text())
    if not cases or len(cases) != len(reference):
        raise ValueError("unexpected case count")
    args.out.mkdir(parents=True, exist_ok=False)
    torch.manual_seed(0)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    allocator = tracked_allocator(trt, torch)
    # Check that allocations made on TensorRT's behalf actually appear in the single
    # allocator high-water mark, before starting the experimental measurement.
    before = torch.cuda.memory_allocated()
    calibration_size = 8 * 1024**2
    ptr = allocator.allocate(calibration_size, 256, 0)
    accounted = torch.cuda.memory_allocated() - before
    if not ptr or accounted < calibration_size or not allocator.deallocate(ptr):
        raise RuntimeError("unified allocator self-check failed")
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    allocator.peak = allocator.calls = 0
    snapshots = []

    def snapshot(stage):
        torch.cuda.synchronize()
        snapshots.append(dict(stage=stage, torch_allocated=torch.cuda.memory_allocated(),
                              torch_peak_allocated=torch.cuda.max_memory_allocated(),
                              torch_reserved=torch.cuda.memory_reserved(),
                              torch_peak_reserved=torch.cuda.max_memory_reserved(),
                              trt_requested=allocator.current, trt_peak_requested=allocator.peak))

    snapshot("before_load")
    start = time.monotonic()
    policy = HybridPolicy(args.text_source, args.text_sha256, args.engine, args.engine_sha256,
                          text_format=args.text_format, gpu_allocator=allocator)
    snapshot("loaded")
    load_s = time.monotonic() - start
    errors, predictions, cache_hits = [], [], 0
    for i, (case, (rgb, prompt), ref) in enumerate(zip(cases, samples, reference)):
        if any(case[k] != ref[k] for k in ("scene", "image_sha256", "prompt", "mirrored", "expected")):
            raise ValueError("case identity differs from reference")
        cache_hit = prompt == policy.prompt
        cache_hits += int(cache_hit)
        horizon = policy.predict(rgb, prompt).numpy()
        ref_actions = np.asarray(ref["actions"], dtype=np.float32)
        if ref_actions.shape != (24, 2) or not np.isfinite(ref_actions).all():
            raise ValueError("invalid reference")
        error = np.abs(horizon - ref_actions).max(axis=0).tolist()
        errors.append(error)
        predictions.append(dict(case=i, prompt=prompt, cache_hit=cache_hit, actions=horizon.tolist(),
                                bearing=bearing(horizon[0, 1]), expected=case["expected"],
                                reference_bearing=ref["predicted"], max_abs_error=error))
        snapshot("case_" + str(i))
    context_bytes = policy.head.engine.device_memory_size
    # Release context before engine and runtime so the final observation checks allocator lifetime.
    del policy.head.context
    del policy.head.engine
    del policy.head.runtime
    del policy
    gc.collect()
    snapshot("released")
    parity = all(row["bearing"] == row["reference_bearing"] for row in predictions)
    max_error = np.max(errors, axis=0).tolist()
    valid = (parity and max(max_error) <= 1e-4 and allocator.calls > 0 and not allocator.sizes
             and not allocator.errors and allocator.resize_requests == 0)
    result = dict(text_format=args.text_format, source_sha256=args.text_sha256,
                  engine_sha256=args.engine_sha256, source_bytes=args.text_source.stat().st_size,
                  engine_bytes=args.engine.stat().st_size, static_context_requirement_bytes=context_bytes,
                  reference_sha256=args.reference_sha256, case_file_sha256=sha256_file(args.inputs / "cases.json"),
                  torch=str(torch.__version__), tensorrt=trt.__version__, cuda=torch.version.cuda,
                  hardware=torch.cuda.get_device_name(), allocator_self_check_bytes=accounted,
                  intercepted_trt_allocations=allocator.calls, resize_requests=allocator.resize_requests,
                  allocator_errors=allocator.errors, trt_allocations_remaining=len(allocator.sizes),
                  initialization_s=load_s, cache_hits=cache_hits, cases=len(cases), max_abs_action_delta=max_error,
                  bearing_parity=parity, passed=valid, snapshots=snapshots)
    (args.out / "predictions.json").write_text(json.dumps(predictions, allow_nan=False) + "\n")
    (args.out / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if not valid:
        raise RuntimeError("allocation accounting or output-parity check failed; see saved summary")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text-format", required=True, choices=("checkpoint", "clip-text-v1"))
    for name in ("text-source", "engine", "inputs", "reference", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("text-sha256", "engine-sha256", "reference-sha256"):
        parser.add_argument("--" + name, required=True)
    profile(parser.parse_args())
