"""One BGR frame or an import-only check inside the experiment's restricted container."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import time

CAMERA = Path("/dev/video0")
DRY = "check"
LIVE = "capture-approved"
PSEUDO = {(1, 3), (1, 5), (1, 7), (1, 8), (1, 9), (5, 0), (5, 2)}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def check_isolation(live):
    require(Path("/.dockerenv").is_file() and os.geteuid() != 0, "private nonroot container required")
    require(os.uname().nodename == "limo-rgb-observer", "unexpected container")
    require(set(os.listdir("/sys/class/net")) == {"lo"}, "unexpected network")
    expected = [b"/sbin/docker-init", b"--", b"/usr/bin/timeout", b"-s", b"KILL", b"8"]
    require(Path("/proc/1/cmdline").read_bytes().split(b"\0")[:6] == expected, "missing local eight-second deadline or private PID namespace")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status["NoNewPrivs"].strip() == "1" and int(status["CapBnd"], 16) == 0, "unexpected privileges")
    require(bool(os.statvfs("/").f_flag & os.ST_RDONLY), "root filesystem must be read only")
    for path in ("/var/run/docker.sock", "/run/docker.sock", "/dev/bus/usb"):
        require(not Path(path).exists(), "unexpected path " + path)
    for path in Path("/dev").rglob("*"):
        try:
            s = path.stat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISBLK(s.st_mode) and not stat.S_ISSOCK(s.st_mode), "unexpected block device or socket " + str(path))
        if stat.S_ISCHR(s.st_mode):
            dev = (os.major(s.st_rdev), os.minor(s.st_rdev))
            allowed = dev in PSEUDO or (live and path == CAMERA and dev[0] == 81)
            require(allowed, "unexpected character device " + str(path))
    require(CAMERA.exists() == live, "camera visibility differs from requested mode")
    if live:
        verify_camera()


def verify_camera():
    node = CAMERA.stat()
    require(stat.S_ISCHR(node.st_mode) and os.major(node.st_rdev) == 81, "expected V4L2 device")
    sysdev = Path(f"/sys/dev/char/{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}").resolve(strict=True)
    require(sysdev.name == CAMERA.name and (sysdev / "name").read_text().strip().startswith("Dabai DC1"), "camera node identity mismatch")
    require((sysdev / "index").read_text().strip() == "0", "expected primary UVC index 0")
    usb = next((p for p in sysdev.parents if (p / "idVendor").is_file() and (p / "idProduct").is_file()), None)
    require(usb is not None and (usb / "idVendor").read_text().strip() == "2bc5"
            and (usb / "idProduct").read_text().strip() == "0557", "unexpected camera USB function")


def frame_metadata(frame):
    require(frame is not None and frame.ndim == 3 and frame.shape[2] == 3
            and min(frame.shape[:2]) > 0 and frame.dtype.name == "uint8", "expected decoded BGR8")
    return {"height": int(frame.shape[0]), "width": int(frame.shape[1]), "encoding": "bgr8",
            "bytes": int(frame.nbytes), "sha256": hashlib.sha256(frame.tobytes(order="C")).hexdigest()}


def capture(cv):
    started = time.monotonic_ns()
    camera = cv.VideoCapture(str(CAMERA), cv.CAP_V4L2)
    try:
        require(camera.isOpened() and camera.getBackendName() == "V4L2", "V4L2 open failed")
        require(bool(camera.get(cv.CAP_PROP_CONVERT_RGB)), "automatic conversion disabled")
        ok, frame = camera.read()
        received = time.monotonic_ns()
        received_unix_ns = time.time_ns()
        require(ok, "single read failed")
        result = frame_metadata(frame)
        result["receipt_unix_ns"] = received_unix_ns
        result["open_to_receipt_ms"] = (received - started) / 1e6
        return result
    finally:
        camera.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=(DRY, LIVE))
    args = parser.parse_args()
    check_isolation(args.mode == LIVE)
    import cv2
    require(cv2.CAP_V4L2 in cv2.videoio_registry.getCameraBackends(), "V4L2 unavailable")
    cv2.setNumThreads(1)
    report = {"experiment": "EXP_RGB_003", "mode": args.mode, "opencv": cv2.__version__,
              "backend": "V4L2", "camera_node_visible": CAMERA.exists(), "frames_read": 0}
    if args.mode == LIVE:
        report["frame"] = capture(cv2)
        report["frames_read"] = 1
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
