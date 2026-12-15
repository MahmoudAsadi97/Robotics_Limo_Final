"""Exercise one hybrid policy with two CPU threads and separate caller CUDA streams."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from threading import Barrier

import torch

from lelan_baseline import sha256_file
from lelan_edge import read_cases
from lelan_hybrid import HybridPolicy

TEXT = "020b4a47d81ed869a183ef3b78c382da3d894fcb18da5cd4477f05223a60cafa"
ENGINE = "a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0"
torch.set_num_threads(2)
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False

cases, samples = read_cases(Path("/assets/public"))
indices = [0,4]
bound = torch.cuda.Stream()
with torch.cuda.stream(bound):
    policy = HybridPolicy(Path("/text.pth"), TEXT, Path("/assets/exports/try2/lelan.fp16.plan"),
                          ENGINE, text_format="clip-text-v1")
    serial = [policy.predict(*samples[i]) for i in indices]
if torch.equal(serial[0],serial[1]):
    raise ValueError("use distinguishable serial reference horizons")
callers = [torch.cuda.Stream(),torch.cuda.Stream()]
assert len({s.cuda_stream for s in [bound]+callers}) == 3
barrier = Barrier(2,timeout=10)


def run(worker):
    errors = []
    with torch.cuda.stream(callers[worker]):
        for _ in range(6):
            barrier.wait()
            actual = policy.predict(*samples[indices[worker]])
            if torch.cuda.current_stream() != callers[worker]:
                raise RuntimeError("predict changed caller's selected CUDA stream")
            errors.append((serial[worker]-actual).abs().max().item())
    return errors


with ThreadPoolExecutor(max_workers=2) as pool:
    rows = list(pool.map(run,range(2)))
report = {
    "source_sha256":sha256_file(Path("/bench/lelan_hybrid.py")),
    "torch":str(torch.__version__), "device":torch.cuda.get_device_name(),
    "text_sha256":TEXT, "engine_sha256":ENGINE, "cases_sha256":sha256_file(Path("/assets/public/cases.json")),
    "distinct_nondefault_streams":3, "threads":2, "horizon_shape":list(serial[0].shape),
    "case_indices":indices, "prompts":[cases[i]["prompt"] for i in indices],
    "image_sha256":[cases[i]["image_sha256"] for i in indices],
    "serial_output_sha256":[hashlib.sha256(v.contiguous().numpy().tobytes()).hexdigest() for v in serial],
    "serial_outputs_max_abs_difference":(serial[0]-serial[1]).abs().max().item(),
    "per_call_max_abs_delta_vs_serial":rows,"passed":max(max(r) for r in rows)==0}
print(json.dumps(report,indent=2))
if not report["passed"]:
    raise RuntimeError("output differed from serial reference")
