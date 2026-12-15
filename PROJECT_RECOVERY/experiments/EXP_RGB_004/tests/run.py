"""Compile the native source with link-time device stubs and check the recorded outcomes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
native = here.parent / "native.c"
scenarios = {"exact": True, "lower_tick": True, "upper_tick": True,
             "outside_tolerance": False, "poll_timeout": False, "short_frame": False}
wrapped = ("open", "ioctl", "mmap", "munmap", "poll", "close")
with tempfile.TemporaryDirectory() as work:
    exe = Path(work) / "mock_camera"
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1",
                    str(native), str(here / "mock_camera.c"), "-o", str(exe), "-lcrypto",
                    *["-Wl,--wrap=" + symbol for symbol in wrapped]], check=True)
    results = {}
    for case, success in scenarios.items():
        p = subprocess.run([str(exe), "capture-approved"], env=dict(os.environ, SCENARIO=case),
                           text=True, capture_output=True, timeout=2)
        assert p.returncode == (0 if success else 1), (case, p.stderr)
        assert json.loads(p.stderr.splitlines()[-1])["stage"] == "closed"
        if success:
            data = json.loads(p.stdout)
            assert data["frames_dequeued"] == 1 and data["bytes"] == 153600
            assert data["sha256"] == hashlib.sha256(bytes(153600)).hexdigest()
        else:
            assert not p.stdout
        results[case] = {"expected_exit": 0 if success else 1, "actual_exit": p.returncode}
    print(json.dumps({"kind": "software-only linked synthetic camera fixture",
                      "native_sha256": hashlib.sha256(native.read_bytes()).hexdigest(),
                      "hardware_devices_accessed": 0, "cases": results}, indent=2))
