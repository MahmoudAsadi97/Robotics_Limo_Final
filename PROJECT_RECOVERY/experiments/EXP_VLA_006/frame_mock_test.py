"""Verify that the raw producer withholds every byte until the camera is released."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
prior = here.parent
mock_file = prior / "EXP_RGB_004/tests/mock_camera.c"
generator_file = prior / "EXP_RGB_005/tests/generate.h"
if hashlib.sha256(mock_file.read_bytes()).hexdigest() != "57117b0d3fc9a1c5831ca7656b3b700606b16510a4cea6e2a62edcfa92b6f5b9":
    raise ValueError("Upstream V4L2 mock changed")


def mock_code():
    code = mock_file.read_text().replace("320 * 240 * 2", "640 * 480 * 2")
    code = code.replace("int __wrap_open(", generator_file.read_text() + "\nint __wrap_open(")
    code = code.replace("f->fmt.pix.width == 320 && f->fmt.pix.height == 240",
                        "f->fmt.pix.width == 640 && f->fmt.pix.height == 480")
    code = code.replace("V4L2_PIX_FMT_YUYV", "V4L2_PIX_FMT_MJPEG")
    code = code.replace("period->denominator == 15", "period->denominator == 30")
    code = code.replace('sizeof(pixels) - (scenario("short_frame") ? 1 : 0)', "fixture_jpeg()")
    code = code.replace("++disposed;\n    return 0;", '++disposed;\n    return scenario("unmap_fail") ? -1 : 0;')
    end = code.rindex("    return 0;")
    code = "#include <errno.h>\nstatic int closed_cleanly;\n" + code[:end] + '''
    if (scenario("close_fail")) return -1;
    closed_cleanly = 1;
    return 0;
}

ssize_t __real_write(int fd, const void *buf, size_t count);
ssize_t __wrap_write(int fd, const void *buf, size_t count) {
    if (fd == STDOUT_FILENO) {
        assert(closed_cleanly && !streaming && disposed == 3 && reads == 1);
        static int called;
        if (!called++) { errno = EINTR; return -1; }
        if (count > 2048) count = 2048;
    }
    return __real_write(fd, buf, count);
}
'''
    return code


with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    subprocess.run([sys.executable, "-B", str(here / "camera_prepare.py"), str(root)], check=True)
    native = root / "probe/native.c"
    mock = root / "mock.c"
    mock.write_text(mock_code())
    exe = root / "fixture"
    operations = ("open", "ioctl", "mmap", "munmap", "poll", "close", "write")
    subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-O1", str(native), str(mock),
                    "-o", str(exe), "-lcrypto", "-ljpeg",
                    *["-Wl,--wrap=" + op for op in operations]], check=True)
    results = {}
    for case in ("exact", "truncated", "poll_timeout", "unmap_fail", "close_fail"):
        run = subprocess.run([str(exe), "capture-approved"], env=dict(os.environ, SCENARIO=case),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=4)
        if case == "exact":
            assert run.returncode == 0 and len(run.stdout) == 921600
            info = json.loads(run.stderr.splitlines()[-1])
            assert json.loads(run.stderr.splitlines()[-2])["stage"] == "closed"
            assert info["rgb8_sha256"] == hashlib.sha256(run.stdout).hexdigest()
        else:
            assert run.returncode != 0 and not run.stdout
        results[case] = {"exit_code": run.returncode, "pipe_bytes": len(run.stdout)}
    print(json.dumps({"context": "link-time hardware substitutes and generated JPEG only",
                      "native_source_sha256": hashlib.sha256(native.read_bytes()).hexdigest(),
                      "results": results}, indent=2))
