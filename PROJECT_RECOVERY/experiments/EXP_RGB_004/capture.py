"""Verify the frozen device boundary before loading the native camera probe."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time


def stage(name):
    print(json.dumps({"stage": name, "monotonic_ns": time.monotonic_ns()}), file=sys.stderr, flush=True)


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("mode", choices=("check", "capture-approved"))
mode = p.parse_args().mode
stage("verify_isolation")
guard_path = Path("/original.py")
if hashlib.sha256(guard_path.read_bytes()).hexdigest() != "787c5233002461b0d73171ecc3d9c494823bd2c82124aa194edcfefdba2c644d":
    raise ValueError("EXP_RGB_003 isolation source changed")
runpy.run_path(str(guard_path))["check_isolation"](mode == "capture-approved")
stage("build_native_probe")
binary = "/tmp/camera-probe"
subprocess.run(["/usr/bin/cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1",
                "/native.c", "-o", binary, "-lcrypto"], check=True)
stage("native_probe")
os.execv(binary, [binary, mode])
