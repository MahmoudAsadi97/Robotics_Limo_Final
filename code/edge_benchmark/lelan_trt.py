"""Compare a Jetson TensorRT 8.x engine and PyTorch using identical cached text features."""
import argparse
import json
from pathlib import Path

from bench import measure, summarize
from lelan_baseline import bearing, load_policy, save, sha256_file


class TrtHead:
    def __init__(self, path, gpu_allocator=None):
        import tensorrt as trt
        import torch

        self.logger = trt.Logger(trt.Logger.WARNING)
        trt.init_libnvinfer_plugins(self.logger, "")
        self.runtime = trt.Runtime(self.logger)
        if gpu_allocator is not None:
            self.runtime.gpu_allocator = gpu_allocator
        self.engine = self.runtime.deserialize_cuda_engine(path.read_bytes())
        if self.engine is None:
            raise RuntimeError("TensorRT engine deserialization failed")
        expected = {"rgb": (1, 3, 224, 224), "language": (1, 512), "actions": (1, 24, 2)}
        if set(self.engine) != set(expected):
            raise ValueError("unexpected TensorRT binding names")
        for name, shape in expected.items():
            if tuple(self.engine.get_binding_shape(name)) != shape or self.engine.get_binding_dtype(name) != trt.float32:
                raise ValueError(f"{name}: incompatible shape or data type")
        self.context = self.engine.create_execution_context()
        self.output = torch.empty(expected["actions"], device="cuda", dtype=torch.float32)
        self.order = list(self.engine)
        self.stream = torch.cuda.current_stream()

    def predict(self, sample):
        rgb, language = sample
        tensors = {"rgb": rgb, "language": language, "actions": self.output}
        pointers = [tensors[name].data_ptr() for name in self.order]
        if not self.context.execute_async_v2(pointers, self.stream.cuda_stream):
            raise RuntimeError("TensorRT execution failed")
        return self.output

    def synchronize(self):
        self.stream.synchronize()


class TorchHead:
    def __init__(self, path):
        model = load_policy(path)
        self.vision = model.vision_encoder.cuda()
        self.actions = model.dist_pred_net.cuda()

    def predict(self, sample):
        import torch

        condition = self.vision(*sample)
        return torch.stack(self.actions(condition), dim=-1)

    def synchronize(self):
        import torch

        torch.cuda.synchronize()


def run(args):
    import numpy as np
    import torch

    if args.warmup < 0 or args.runs < 1:
        raise ValueError("invalid warmup or run count")
    if sha256_file(args.model) != args.sha256:
        raise ValueError("model digest differs")
    args.out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    rows = json.loads((args.inputs / "reference.json").read_text())
    buffers = json.loads((args.inputs / "buffers.json").read_text())
    if not rows:
        raise ValueError("empty reference set")
    samples = []
    output = []
    adapter = TrtHead(args.model) if args.runtime == "trt" else TorchHead(args.model)
    with torch.inference_mode():
        for i, row in enumerate(rows):
            sample = []
            for key, shape in (("rgb", (1, 3, 224, 224)), ("language", (1, 512))):
                path = args.inputs / f"{key}-{i}.bin"
                if sha256_file(path) != buffers[path.name]:
                    raise ValueError(f"{path.name}: exported input digest differs")
                data = np.fromfile(str(path), dtype=np.float32).reshape(shape)
                sample.append(torch.from_numpy(data).cuda())
            samples.append(sample)
            pred = adapter.predict(sample).detach().float().cpu()[0].numpy()
            if pred.shape != (24, 2) or not np.isfinite(pred).all():
                raise ValueError("nonfinite or malformed predictions")
            ref = np.asarray(row["actions"], dtype=np.float32)
            max_error = np.abs(pred - ref).max(axis=0).tolist()
            output.append(dict(scene=row["scene"], prompt=row["prompt"], mirrored=row["mirrored"],
                               rgb_sha256=row["image_sha256"], predicted=bearing(pred[0, 1]),
                               reference=bearing(ref[0, 1]), expected=row["expected"],
                               max_abs_error=max_error, actions=pred.tolist()))
        times = measure(adapter, samples, args.warmup, args.runs)
    summary = dict(runtime=args.runtime, model_sha256=args.sha256, model_bytes=args.model.stat().st_size,
                   scope="device-resident RGB and cached FP32 instruction embedding to GPU actions",
                   reference_sha256=sha256_file(args.inputs / "reference.json"), cases=len(rows),
                   max_linear_error_m_s=max(r["max_abs_error"][0] for r in output),
                   max_angular_error_rad_s=max(r["max_abs_error"][1] for r in output),
                   matches_fp32=sum(r["predicted"] == r["reference"] for r in output),
                   bearing_matches=sum(r["predicted"] == r["expected"] for r in output),
                   runs=args.runs, warmup=args.warmup, **summarize(times))
    save(args.out / "predictions.json", output)
    save(args.out / "latencies_ms.json", times)
    save(args.out / "summary.json", summary)
    print(json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, choices=("trt", "torch"))
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--warmup", default=16, type=int)
    parser.add_argument("--runs", default=80, type=int)
    run(parser.parse_args())
