"""Assemble the one-frame camera producer from the exact verified EXP_RGB_005 source."""
import hashlib
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
prior = here.parent / "EXP_RGB_005"
scratch = Path(sys.argv[1])


def checked(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"{path.name} differs from the verified camera source")


for name, sha in {
    "prepare.py": "477186eced443aa1197ec23883d74dd213a0c302bbf85cfa6cde0e92260ac223",
    "native.patch": "9f9f0d0b2b554e773c6b286aa67036849aa3f682737dd43a238befb558cb501d",
    "jpeg_decode.h": "83527de59f3532a377a2a7517e3e15f55f04e7c7cf8559a964790065ba613f9e",
}.items():
    checked(prior / name, sha)
subprocess.run([sys.executable, "-B", str(prior / "prepare.py"), str(scratch)], check=True)
probe = scratch / "probe"
native = probe / "native.c"
checked(native, "0afa06283f77816c788327784c46e8faffd3e71e8a6ae3f437b9c1da442dc1f6")
subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-s", "-d", str(probe), "-p0",
                "-i", str(here / "frame_transfer.patch")], check=True)

def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"Unexpected {path.name} source")
    path.write_text(text.replace(old, new))


replace_once(native, '#include "frame_transfer.h"', (here / "frame_transfer.h").read_text())
launcher = probe / "capture.py"
checked(launcher, "a89226526d3fa54d016e418022d942580f1deea3a39ed4498925654d0301c996")
replace_once(launcher, 'choices=("check", "capture-approved")', 'choices=("fixture", "capture-approved")')
runner = probe / "run.sh"
checked(runner, "4e0d1305d51f18f3b754da1a9226414cba7cac756d42eac2bcf6d49c80e88bbf")
replace_once(runner, 'mode=${1:-check}', 'mode=${1:-fixture}')
replace_once(runner, '"$mode" != check', '"$mode" != fixture')
replace_once(runner, 'run.sh check | capture-approved', 'run.sh fixture | capture-approved')
replace_once(runner, '--runtime runc', '--runtime runc --log-driver none')
replace_once(runner, '--memory 500m', '--memory 500m --memory-swap 500m')
