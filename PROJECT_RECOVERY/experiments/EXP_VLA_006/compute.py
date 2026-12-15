"""One fixed-prompt, report-only inference from a bounded stdin RGB8 payload."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import time

FRAME_BYTES = 640 * 480 * 3
PROMPT = "chair"
TEXT_SHA = "020b4a47d81ed869a183ef3b78c382da3d894fcb18da5cd4477f05223a60cafa"
ENGINE_SHA = "a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0"
PSEUDO = {"null", "zero", "full", "random", "urandom", "tty", "ptmx", "pts/ptmx"}
JETSON = {"fb0", "nvmap", "nvidiactl", "nvhost-as-gpu", "nvhost-ctrl", "nvhost-ctrl-gpu",
          "nvhost-dbg-gpu", "nvhost-gpu", "nvhost-nvdec", "nvhost-nvjpg", "nvhost-nvjpg1",
          "nvhost-ofa", "nvhost-prof-gpu", "nvhost-vic"}
GPU_NODES = {"nvgpu/igpu0/" + name for name in
             ("as", "channel", "ctrl", "ctxsw", "dbg", "power", "prof", "prof-ctx", "prof-dev", "tsg")}


def check_isolation():
    if (not Path("/.dockerenv").is_file() or os.geteuid() == 0
            or os.uname().nodename != "lelan-report-only"
            or set(os.listdir("/sys/class/net")) != {"lo"}
            or not (os.statvfs("/").f_flag & os.ST_RDONLY)):
        raise RuntimeError("expected private read-only nonroot GPU container")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    if status["NoNewPrivs"].strip() != "1" or int(status["CapBnd"], 16):
        raise RuntimeError("unexpected process privileges")
    if any(Path(p).exists() for p in ("/dev/bus/usb", "/dev/ydlidar", "/run/docker.sock", "/tmp/argus_socket")):
        raise RuntimeError("unexpected hardware or host socket")
    dev = Path("/dev")
    allowed = PSEUDO | JETSON | GPU_NODES
    for p in dev.rglob("*"):
        if p in (dev / "stdin", dev / "stdout", dev / "stderr"):
            continue  # Standard Linux aliases for this container's attached pipes.
        try:
            mode = p.stat().st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISBLK(mode) or stat.S_ISSOCK(mode) or (stat.S_ISCHR(mode) and str(p.relative_to(dev)) not in allowed):
            raise RuntimeError("unexpected device: " + str(p))


def main():
    check_isolation()
    payload = sys.stdin.buffer.read(FRAME_BYTES + 1)
    if len(payload) != FRAME_BYTES:
        raise ValueError(f"expected exactly {FRAME_BYTES} RGB8 bytes and EOF; received {len(payload)}")
    digest = hashlib.sha256(payload).hexdigest()
    from PIL import Image
    import torch
    from lelan_baseline import STANFORD_CHECKPOINT_SHA256
    from lelan_hybrid import HybridPolicy

    rgb = Image.frombytes("RGB", (640, 480), payload)
    del payload
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    start = time.perf_counter_ns()
    model = HybridPolicy(Path("/text.pth"), TEXT_SHA, Path("/engine.plan"), ENGINE_SHA,
                         text_format="clip-text-v1")
    torch.cuda.synchronize()
    loaded = time.perf_counter_ns()
    actions = model.predict(rgb, PROMPT).tolist()
    torch.cuda.synchronize()
    finished = time.perf_counter_ns()
    return dict(experiment="EXP_VLA_006", prompt=PROMPT, input_rgb_sha256=digest, input_shape=[480, 640, 3],
                model="Stanford Mobiπ LeLaN, compact FP32 CLIP text / FP16-enabled TensorRT head",
                checkpoint_sha256=STANFORD_CHECKPOINT_SHA256, engine_sha256=ENGINE_SHA, text_sha256=TEXT_SHA,
                timing_ms=dict(load_and_hash=(loaded-start)/1e6, first_prediction=(finished-loaded)/1e6),
                units=["m/s", "rad/s"], actions=actions)


if __name__ == "__main__":
    # Keep third-party native-library diagnostics out of the result stream.
    with os.fdopen(os.dup(1), "w") as result:
        os.dup2(2, 1)
        print(json.dumps(main(), allow_nan=False), file=result, flush=True)
