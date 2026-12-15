"""Reconstruct the MJPEG variant in a private scratch tree from frozen local sources."""
import hashlib
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
prior = here.parent / "EXP_RGB_004"
scratch = Path(sys.argv[1])
target = scratch / "probe"
target.mkdir()
guard = scratch / "EXP_RGB_003"
guard.mkdir()
files = {
    prior/'native.c': ('d4b280e16be0f022d585b28d6fd59623fe9c1f424993e08fc69fa4698ab28950', target/'native.c'),
    prior/'capture.py': ('1090b6ae4248ac559924036460f281ed71ad07c18b3f4ae5f33ae9ccb1ccd9d5', target/'capture.py'),
    prior/'run.sh': ('4e0d1305d51f18f3b754da1a9226414cba7cac756d42eac2bcf6d49c80e88bbf', target/'run.sh'),
    here.parent/'EXP_RGB_003/capture.py': ('787c5233002461b0d73171ecc3d9c494823bd2c82124aa194edcfefdba2c644d', guard/'capture.py')
}
for original, (expected, path) in files.items():
    data = original.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Changed prior source: {original}')
    path.write_bytes(data)
subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-s", "-d", str(target), "-p0",
                "-i", str(here/"native.patch")], check=True)
native = target / "native.c"
native.write_text(native.read_text().replace('#include "jpeg_decode.h"', (here/'jpeg_decode.h').read_text()))
launcher = target/'capture.py'
launcher.write_text(launcher.read_text().replace('"-lcrypto"', '"-lcrypto", "-ljpeg"'))
