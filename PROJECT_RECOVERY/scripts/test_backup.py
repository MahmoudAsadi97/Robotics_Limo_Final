import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from backup import eligible, verify


class BackupTests(unittest.TestCase):
    def test_only_portable_sources_and_scoped_figure(self):
        for name in ("code/x.py", "PROJECT_RECOVERY/config/environment.example.env", "AGENTS.md",
                     "PROJECT_RECOVERY/analysis/edge_latency.png",
                     "PROJECT_RECOVERY/experiments/EXP_MASKED_TRAIN_001/source.patch",
                     "PROJECT_RECOVERY/experiments/EXP_HYBRID_STREAM_003/prior-source.sha256",
                     "PROJECT_RECOVERY/experiments/EXP_RGB_004/native.c",
                     "PROJECT_RECOVERY/experiments/EXP_SCAN_009/example/scan-profile-wheel-reference.png",
                     "PROJECT_RECOVERY/experiments/EXP_SHADOW_014/example/camera.stderr",
                     "PROJECT_RECOVERY/experiments/EXP_RGB_005/jpeg_decode.h"):
            self.assertTrue(eligible(name))
        for name in ("PROJECT_RECOVERY/config/secret.env", "code/checkpoint.pth", "code/../x.py",
                     "/code/x.py", ".git/config", "PROJECT_RECOVERY/scene.jpg",
                     "PROJECT_RECOVERY/experiments/EXP_SHADOW_014/example/camera.stdout"):
            self.assertFalse(eligible(name))

    def test_verify_detects_content_change(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "snapshot.tar.gz"
            expected = hashlib.sha256(b"original").hexdigest()
            manifest = dict(base="example", sha256={"README.md": expected})
            with tarfile.open(path, "x:gz") as archive:
                for name, data in [("source/README.md", b"changed"),
                                   ("manifest.json", json.dumps(manifest).encode())]:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))
            with self.assertRaisesRegex(ValueError, "invalid member"):
                verify(path)
