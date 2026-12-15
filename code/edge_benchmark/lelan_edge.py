"""Measure the single-frame LeLaN policy on local images without any ROS connection."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import time

from bench import measure, process_peak_rss_mb, summarize
from lelan_baseline import bearing, load_policy, predict_actions, process_observation, save, sha256_file


def read_cases(directory):
    from PIL import Image, ImageOps

    cases = json.loads((directory / "cases.json").read_text())
    if not cases:
        raise ValueError("the case manifest is empty")
    samples = []
    for case in cases:
        path = directory / "inputs" / (case["scene"] + ".jpg")
        if sha256_file(path) != case["image_sha256"]:
            raise ValueError(f"input hash mismatch for {path.name}")
        with Image.open(path) as image:
            rgb = image.convert("RGB")
            if case["mirrored"]:
                rgb = ImageOps.mirror(rgb)
        samples.append((rgb, case["prompt"]))
    return cases, samples


class Policy:
    def __init__(self, model, scope):
        self.model = model
        self.scope = scope

    def tensors(self, sample):
        import clip

        rgb, prompt = sample
        return process_observation(rgb).cuda(), clip.tokenize([prompt]).cuda()

    def predict(self, sample):
        if self.scope == "model-only":
            return predict_actions(self.model, *sample)
        return predict_actions(self.model, *self.tensors(sample)).float().cpu()

    def synchronize(self):
        import torch

        torch.cuda.synchronize()


def benchmark(args):
    import torch
    import torchvision
    from PIL import __version__ as pillow_version

    if args.warmup < 0 or args.runs < 1:
        raise ValueError("warmup must be nonnegative and runs must be positive")
    args.out.mkdir(parents=True, exist_ok=False)
    if sha256_file(args.weights) != args.sha256:
        raise ValueError("checkpoint failed SHA-256 verification")
    torch.manual_seed(0)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    cases, samples = read_cases(args.inputs)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable; this comparison requires CUDA")
    initialized = time.perf_counter()
    model = load_policy(args.weights).cuda()
    torch.cuda.synchronize()
    init_s = time.perf_counter() - initialized
    policy = Policy(model, args.scope)
    predictions = []
    with torch.inference_mode(), torch.autocast(device_type="cuda", dtype=torch.float16,
                                               enabled=args.precision == "amp-fp16"):
        if args.scope == "model-only":
            samples = [policy.tensors(sample) for sample in samples]
        for case, sample in zip(cases, samples):
            actions = policy.predict(sample).float().cpu()
            if tuple(actions.shape) != (1, 24, 2) or not torch.isfinite(actions).all():
                raise ValueError("invalid action horizon")
            predicted = bearing(float(actions[0, 0, 1]))
            predictions.append(dict(**case, predicted=predicted, actions=actions[0].tolist()))
        save(args.out / "predictions.json", predictions)
        latencies = measure(policy, samples, args.warmup, args.runs)
    summary = dict(
        timestamp_utc=datetime.now(timezone.utc).isoformat(), checkpoint=args.weights.name,
        weights_sha256=args.sha256, checkpoint_bytes=args.weights.stat().st_size,
        registered_parameters=sum(p.numel() for p in model.parameters()),
        cases_sha256=sha256_file(args.inputs / "cases.json"), case_count=len(cases),
        bearing_matches=sum(row["predicted"] == row["expected"] for row in predictions),
        scope=args.scope, precision=args.precision, batch_size=1, warmup=args.warmup,
        runs=args.runs, torch=str(torch.__version__), torchvision=str(torchvision.__version__),
        pillow=pillow_version, python=platform.python_version(), cuda=torch.version.cuda,
        cudnn=torch.backends.cudnn.version(), gpu=torch.cuda.get_device_name(0),
        gpu_capability=torch.cuda.get_device_capability(0), tf32=False,
        peak_torch_allocated_mb=torch.cuda.max_memory_allocated() / 1e6,
        peak_torch_reserved_mb=torch.cuda.max_memory_reserved() / 1e6,
        process_peak_rss_mb=process_peak_rss_mb(), initialization_s=init_s, **summarize(latencies),
    )
    save(args.out / "latencies_ms.json", latencies)
    save(args.out / "summary.json", summary)
    print(json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--sha256", required=True, help="expected checkpoint SHA-256")
    parser.add_argument("--inputs", type=Path, required=True, help="prepared scenes and cases.json")
    parser.add_argument("--out", type=Path, required=True, help="new directory for this run")
    parser.add_argument("--precision", choices=("fp32", "amp-fp16"), required=True)
    parser.add_argument("--scope", choices=("model-only", "decoded-rgb-to-actions"), required=True)
    parser.add_argument("--warmup", type=int, default=8)
    parser.add_argument("--runs", type=int, default=32)
    benchmark(parser.parse_args())
