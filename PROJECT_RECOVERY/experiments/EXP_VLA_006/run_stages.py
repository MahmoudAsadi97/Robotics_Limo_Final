"""One private in-memory RGB handoff, followed by report-only inference."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FRAME_BYTES = 640 * 480 * 3
TEXT = "020b4a47d81ed869a183ef3b78c382da3d894fcb18da5cd4477f05223a60cafa"
ENGINE = "a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0"
CHECKPOINT = "654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48"


def save(path, data):
    with path.open("x") as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write("\n")


def source_digests():
    paths = [HERE / n for n in ("run_stages.py", "camera.sh", "camera_prepare.py", "frame_transfer.h",
                                 "frame_transfer.patch", "compute.py", "run_compute.sh")]
    for folder, names in (("EXP_RGB_005", ("prepare.py", "native.patch", "jpeg_decode.h")),
                          ("EXP_RGB_004", ("native.c", "capture.py", "run.sh")),
                          ("EXP_RGB_003", ("capture.py",))):
        paths.extend(HERE.parent / folder / n for n in names)
    paths.extend(ROOT / "code/edge_benchmark" / n for n in
                 ("bench.py", "lelan_baseline.py", "lelan_edge.py", "lelan_hybrid.py", "lelan_trt.py", "lelan_text.py"))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def camera_receipt(stderr, mode):
    records = [json.loads(s) for s in stderr.decode().splitlines() if s.startswith("{")]
    receipts = [v for v in records if v.get("experiment") == "EXP_VLA_006" and "rgb8_sha256" in v]
    if len(receipts) != 1:
        raise ValueError("expected one camera receipt")
    rec = receipts[0]
    if (rec["mode"], rec["width"], rec["height"], rec["rgb_encoding"], rec["rgb_bytes"]) != (
            mode, 640, 480, "RGB8", FRAME_BYTES):
        raise ValueError("camera scope or decoded format differs")
    if mode == "capture-approved":
        stages = [v.get("stage") for v in records]
        if stages.count("dequeue_one_frame") != 1 or "stream_off" not in stages or "closed" not in stages:
            raise ValueError("missing single-frame or camera cleanup evidence")
    return rec


def run(mode, folder):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    hashes = source_digests()
    if folder.parent != HERE:
        raise ValueError("select an output folder in this experiment")
    if mode == "capture-approved":
        guard = json.loads((folder / "host-precheck.json").read_text())
        fixture = json.loads((HERE / "fixture/result.json").read_text())
        if not (guard["passed"] and fixture["passed"] and fixture["source_sha256"] == hashes
                and (folder / "approval.json").exists()):
            raise ValueError("current preflight, rehearsal and physical approval required")
    else:
        folder.mkdir(mode=0o700, exist_ok=False)
    save(folder / "intent.json", {"mode": mode, "start_utc": datetime.now(timezone.utc).isoformat(),
                                  "source_sha256": hashes})
    start = time.monotonic()
    stage = "camera"
    result = {"mode": mode, "passed": False, "source_sha256": hashes}
    try:
        cap = subprocess.run(["bash", str(HERE / "camera.sh"), mode], capture_output=True, timeout=14)
        # Camera stdout is pixel data. It must never enter a file, terminal, or error report.
        frame = cap.stdout
        (folder / "camera-trace.txt").write_text(cap.stderr.decode())
        result["camera_exit"] = cap.returncode
        if cap.returncode or len(frame) != FRAME_BYTES:
            raise ValueError("camera stage failed or returned an incomplete RGB frame")
        rec = camera_receipt(cap.stderr, mode)
        digest = hashlib.sha256(frame).hexdigest()
        if digest != rec["rgb8_sha256"]:
            raise ValueError("camera output digest mismatch")
        if mode == "fixture" and digest != "58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675":
            raise ValueError("generated frame differs from the frozen fixture")
        result["camera"] = rec
        stage = "inference"
        prediction = subprocess.run(["bash", str(HERE / "run_compute.sh")], input=frame,
                                    capture_output=True, timeout=min(76, 90 - (time.monotonic() - start)))
        del frame, cap
        result["compute_exit"] = prediction.returncode
        (folder / "compute-trace.txt").write_text(prediction.stderr.decode())
        if prediction.returncode:
            raise ValueError("compute stage failed")
        report = json.loads(prediction.stdout)
        actions = report["actions"]
        if (report["experiment"] != "EXP_VLA_006" or report["input_rgb_sha256"] != digest or
                report["prompt"] != "chair" or report["units"] != ["m/s", "rad/s"] or
                report["input_shape"] != [480, 640, 3] or report["text_sha256"] != TEXT or
                report["engine_sha256"] != ENGINE or report["checkpoint_sha256"] != CHECKPOINT or
                len(actions) != 24 or any(len(pair) != 2 or not all(math.isfinite(v) for v in pair)
                                          for pair in actions)):
            raise ValueError("input, model, or output horizon differs from the proposal")
        result.update(passed=True, inference=report)
    except Exception as exc:
        # Keep exception data bounded. Never include a subprocess's captured stdout.
        result.update(failed_stage=stage, error_type=type(exc).__name__)
        if isinstance(exc, ValueError):
            result["error"] = str(exc)
    finally:
        result["end_utc"] = datetime.now(timezone.utc).isoformat()
        result["total_s"] = time.monotonic() - start
        save(folder / "result.json", result)
    print(json.dumps({"mode": mode, "passed": result["passed"], "result": str(folder / "result.json")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["fixture", "capture-approved"])
    parser.add_argument("folder", type=Path)
    opt = parser.parse_args()
    raise SystemExit(run(opt.mode, opt.folder.resolve()))
