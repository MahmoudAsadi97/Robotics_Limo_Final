"""Exercise publication checks with synthetic files in disposable Git repositories."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from check_publication import BRANCH, EXPECTED_REMOTE, LEDGER

SCRIPT = Path(__file__).resolve().with_name("check_publication.py")
PROJECT = SCRIPT.parents[2]


class PublicationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/" + BRANCH)
        self.git("remote", "add", "origin", EXPECTED_REMOTE)
        ledger = self.root / LEDGER
        ledger.mkdir(parents=True)
        self.private = b"synthetic course fixture"
        rows = {k: {"filename": k + ".pdf", "sha256": hashlib.sha256(self.private + k.encode()).hexdigest()}
                for k in ("proposal", "team", "backup", "lab", "assignment")}
        (ledger/"sources.json").write_text(json.dumps(rows))
        (ledger/"members.csv").write_text("source,member,bytes,sha256\n")
        self.git("add", ".")
        self.commit("reference inventory")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env, text=True, stderr=subprocess.PIPE)

    def commit(self, msg):
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", msg)

    def check(self, *args, status=0):
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=self.root, env=self.env,
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, status, (proc.stdout, proc.stderr))
        return json.loads(proc.stdout) if proc.stdout else None

    def test_digest_uses_staged_content_including_renamed_original(self):
        path = self.root/"new_source.rs"
        path.write_bytes(b"fn main() {}\n")
        self.git("add", path.name)
        path.write_bytes(self.private + b"proposal")
        self.assertEqual(self.check()["blocked"], [])
        self.git("add", path.name)
        path.write_bytes(b"visible worktree is clean")
        bad = self.check(status=1)["blocked"]
        self.assertEqual([x["path"] for x in bad], [path.name])
        self.assertIn("content digest", bad[0]["reason"])

    def test_removed_intermediate_media_detected_in_outgoing_range(self):
        path = self.root/"innocent.txt"
        path.write_bytes(bytes.fromhex("ffd8ffe0") + b"synthetic")
        self.git("add", path.name)
        self.commit("intermediate fixture")
        self.git("rm", "-q", path.name)
        self.commit("remove intermediate file")
        self.assertEqual(self.git("diff", "--name-only", self.base, "HEAD"), "")
        bad = self.check("--range", self.base, "HEAD", status=1)["blocked"]
        self.assertEqual(bad[0]["path"], path.name)

    def test_plot_allowance_pins_the_approved_bytes(self):
        name = "PROJECT_RECOVERY/analysis/edge_latency.png"
        dest = self.root/name
        dest.parent.mkdir(parents=True)
        shutil.copyfile(PROJECT/name, dest)
        self.git("add", name)
        self.assertEqual(self.check()["blocked"], [])
        with dest.open("ab") as out:
            out.write(b"altered")
        self.git("add", name)
        self.assertEqual(self.check(status=1)["blocked"][0]["path"], name)

    def test_unexpected_push_destination_and_branch_are_rejected(self):
        self.git("config", "remote.origin.pushurl", "https://example.invalid/synthetic.git")
        self.check(status=2)
        self.git("config", "--unset", "remote.origin.pushurl")
        self.git("checkout", "-qb", "unrelated")
        self.check(status=2)
