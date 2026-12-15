"""Stationary RGB-D observation on the classroom Dabai; distances are from the camera."""
import ctypes
from pathlib import Path
import runpy
import subprocess
import time

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent


def restore_preview():
    # The SDK may release interface 0 before interface 1. Its partial rebind can
    # leave uvcvideo attached with no V4L2 nodes even after the SDK exits.
    if Path('/sys/class/video4linux/video0').exists():
        return
    usb = Path('/sys/bus/usb/devices/1-3.2')
    if (usb/'idVendor').read_text().strip() != '2bc5' or (usb/'idProduct').read_text().strip() != '0557':
        raise RuntimeError('Dabai RGB interface changed during capture')
    matching = [p for p in usb.parent.glob('*/idProduct') if p.read_text().strip() == '0557'
                and (p.parent/'idVendor').read_text().strip() == '2bc5']
    if len(matching) != 1:
        raise RuntimeError('Dabai RGB interface is ambiguous')
    lib = ctypes.CDLL('libusb-1.0.so.0')
    context = ctypes.c_void_p()
    if lib.libusb_init(ctypes.byref(context)) != 0:
        raise RuntimeError('Cannot initialize USB camera release')
    lib.libusb_open_device_with_vid_pid.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
    lib.libusb_open_device_with_vid_pid.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(lib.libusb_open_device_with_vid_pid(context, 0x2bc5, 0x0557))
    try:
        if not handle:
            raise RuntimeError('Cannot open Dabai RGB interface for release')
        if lib.libusb_kernel_driver_active(handle, 0) == 1 and lib.libusb_detach_kernel_driver(handle, 0):
            raise RuntimeError('Failed to release partial camera binding')
        if lib.libusb_attach_kernel_driver(handle, 0):
            raise RuntimeError('Failed to restore camera driver')
    finally:
        if handle:
            lib.libusb_close(handle)
        lib.libusb_exit(context)


def capture_pair():
    inspect = runpy.run_path(str(HERE.parents[1]/'PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023/scan_claim.py'))['inspect_host']
    if not inspect()['passed']:
        raise RuntimeError('Stationary sensor ownership check failed')
    try:
        run = subprocess.run(['bash', str(HERE/'rgbd_pair.sh')], capture_output=True, timeout=40)
        if run.returncode:
            raise RuntimeError('RGB-D capture failed: ' + run.stderr.decode(errors='replace')[-350:])
    finally:
        time.sleep(.5)
        restore_preview()
        if not inspect()['passed']:
            raise RuntimeError('Sensor release check failed')
    header, data = run.stdout.split(b'\n', 1)
    count, scale, fx, fy, cx, cy, skew = map(float, header.split())
    rgb = cv2.imdecode(np.frombuffer(data[:int(count)], np.uint8), cv2.IMREAD_COLOR)
    depth = np.frombuffer(data[int(count):], '<u2').reshape(480, 640) * (.001 * scale)
    if rgb is None or rgb.shape != (480, 640, 3) or not np.isfinite([fx, fy, cx, cy, scale, skew]).all():
        raise ValueError('Invalid RGB-D pair')
    if min(fx, fy, scale) <= 0 or skew > 50:
        raise ValueError('Invalid calibration or frame timing')
    return rgb, depth, (fx, fy, cx, cy), skew


def rank(candidates, depth, intrinsics):
    fx, fy, cx, cy = intrinsics
    estimates = []
    for candidate in candidates:
        x, y, right, bottom = candidate['box']
        dx, dy = (right-x)*.25, (bottom-y)*.25
        rows, cols = np.mgrid[int(y+dy):int(bottom-dy), int(x+dx):int(right-dx)]
        z = depth[rows, cols]
        valid = np.isfinite(z) & (z > 0)
        if not z.size or valid.sum() < max(16, z.size*.5):
            estimates.append(None)
            continue
        distance = z[valid] * np.sqrt(1 + ((cols[valid]-cx)/fx)**2 + ((rows[valid]-cy)/fy)**2)
        estimates.append(np.percentile(distance, [25, 50, 75]).tolist())
    if not estimates or any(e is None for e in estimates):
        return estimates, None
    order = sorted(range(len(estimates)), key=lambda i: estimates[i][1])
    first = order[0]
    if any(estimates[first][2] >= estimates[i][0] for i in order[1:]):
        return estimates, None
    return estimates, first
