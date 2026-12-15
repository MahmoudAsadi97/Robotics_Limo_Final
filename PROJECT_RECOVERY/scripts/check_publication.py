"""Audit staged Git blobs, or all commits in --range BASE TIP, without network or index writes."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import PurePosixPath
import re
import subprocess
import sys

from backup import EXPECTED_REMOTE

BRANCH = "Mahmoud_Dev"
LEDGER = "PROJECT_RECOVERY/evidence/references/"
SCAN = "PROJECT_RECOVERY/experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/"
PLOTS = {
    "PROJECT_RECOVERY/analysis/edge_latency.png": "811fcbe80221d5f26ce60d3940a3f4d35a9d648696bfad5766de0fa440098e3e",
    SCAN + "scan-profile.png": "d1a18224349d3e793cf7445e07c3e8759fec5f08e1cc25c2db2c7b4953c89881",
    SCAN + "scan-profile-wheel-reference.png": "068f685a8611c7251fccddd14ee66733dba0433820386989eb94eef1338b29a4",
}
LOCAL_SUFFIXES = set((".pdf .docx .zip .gz .tgz .tar .bz2 .xz .7z .rar .whl "
                      ".png .jpg .jpeg .bmp .gif .tif .tiff .webp .heic .heif .dng "
                      ".mp4 .mov .mkv .avi .webm .bag .db3 .mcap .pcd "
                      ".onnx .plan .engine .pth .pt .ckpt .safetensors .npy .npz .h5").split())
SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"PK\x03\x04", b"PK\x05\x06",
              b"%PDF-", b"\x1f\x8b\x08", b"\xfd7zXZ\x00", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07",
              b"\x89MCAP0\r\n", b"#ROSBAG", b"SQLite format 3\x00", b"\x93NUMPY", b"\x89HDF\r\n\x1a\n")
SENSITIVE_TEXT = re.compile(rb"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"
                            rb"|(?:gh[pousr]_|github_pat_|hf_)[A-Za-z0-9_]{24,}"
                            rb"|data:(?:image/[a-z0-9.+-]+|application/(?:pdf|zip));base64,[A-Za-z0-9+/]{16,}", re.I)


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], stderr=subprocess.DEVNULL)


def commit(ref):
    if not ref or ref.startswith("-"):
        raise ValueError("invalid Git revision")
    return git("rev-parse", "--verify", ref + "^{commit}").decode().strip()


def protected(base):
    src = json.loads(git("show", base + ":" + LEDGER + "sources.json"))
    entries = [src[k] for k in ("proposal", "team", "backup", "lab", "assignment")]
    names = {e["filename"].casefold() for e in entries}
    hashes = {e["sha256"] for e in entries}
    members = csv.DictReader(io.StringIO(git("show", base + ":" + LEDGER + "members.csv").decode()))
    hashes.update(row["sha256"] for row in members
                  if PurePosixPath(row["member"]).suffix.lower() in LOCAL_SUFFIXES and int(row["bytes"]) > 0)
    return names, hashes


def candidates(base, tip):
    # A final tree diff can miss a private file committed, then deleted, in the same push.
    options = ["--raw", "--no-abbrev", "--no-renames", "--diff-filter=ACMT", "-z"]
    entries = set()
    revisions = git("rev-list", base + ".." + tip).decode().split() if tip else [None]
    for rev in revisions:
        raw = (git("diff-tree", "-m", "-r", "--root", "--no-commit-id", *options, rev) if rev
               else git("diff", "--cached", *options, base, "--"))
        fields = raw.split(b"\0")
        for meta, name in zip(fields[0:-1:2], fields[1:-1:2]):
            _, mode, _, oid, _ = meta.split()
            entries.add((os.fsdecode(name), mode.decode(), oid.decode()))
    return entries


def inspect_object(oid):
    digest = hashlib.sha256()
    first = tail = b""
    sensitive = binary = False
    with subprocess.Popen(["git", "--no-replace-objects", "cat-file", "blob", oid], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as reader:
        while True:
            chunk = reader.stdout.read(1024 * 1024)
            if not chunk:
                break
            if not first:
                first = chunk[:512]
            digest.update(chunk)
            sensitive |= bool(SENSITIVE_TEXT.search(tail + chunk))
            binary |= b"\x00" in chunk
            tail = chunk[-192:]
        if reader.wait():
            raise ValueError("a queued blob was unavailable")
    media = (first.startswith(SIGNATURES) or first[4:8] == b"ftyp" or first[257:262] == b"ustar"
             or (first.startswith(b"RIFF") and first[8:12] in (b"WEBP", b"AVI ", b"WAVE")))
    return digest.hexdigest(), media, sensitive, binary, first.startswith(b"version https://git-lfs.github.com/spec/v1\n")


def audit(revs=None):
    if git("branch", "--show-current").decode().strip() != BRANCH:
        raise ValueError("current branch must be " + BRANCH)
    canonical = {EXPECTED_REMOTE, "git@github.com:mahmoud-oscar-tofa/limo_nav.git",
                 "ssh://git@github.com/mahmoud-oscar-tofa/limo_nav.git"}
    destinations = git("remote", "get-url", "--push", "--all", "origin").decode().splitlines()
    if not destinations or not set(destinations).issubset(canonical) or git("remote", "get-url", "origin").decode().strip() not in canonical:
        raise ValueError("origin fetch or push URL differs from the intended project")
    if not revs and git("ls-files", "-u", "-z"):
        raise ValueError("index contains unresolved entries")
    base, tip = (map(commit, revs) if revs else (commit("HEAD"), None))
    if tip:
        git("merge-base", "--is-ancestor", base, tip)
    names, hashes = protected(base)
    queued = candidates(base, tip)
    findings, warnings, checked = [], [], {}
    for path, mode, oid in sorted(queued):
        if mode == "160000":
            warnings.append({"path": path, "reason": "submodule commit reference"})
            continue
        if oid not in checked:
            checked[oid] = inspect_object(oid)
        sha, media, sensitive, binary, lfs = checked[oid]
        item = PurePosixPath(path)
        reason = None
        if item.name.casefold() in names or sha in hashes:
            reason = "protected reference name or content digest"
        elif sensitive:
            reason = "possible credential or embedded private media"
        elif lfs:
            reason = "Git LFS content pointer"
        elif PLOTS.get(path) == sha:
            continue
        elif item.suffix.lower() in LOCAL_SUFFIXES or media:
            reason = "local document, media, archive, recording or model artifact"
        elif binary:
            warnings.append({"path": path, "blob": oid, "reason": "unrecognized binary; inspect before publication"})
        if reason:
            findings.append({"path": path, "blob": oid, "reason": reason})
    return {"branch": BRANCH, "mode": "commit range" if tip else "staged index", "base": base, "tip": tip,
            "changed_path_versions": len(queued), "unique_blobs": len(checked), "blocked": findings, "review": warnings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", nargs=2, metavar=("BASE", "TIP"), help="audit all added and modified blobs in BASE..TIP")
    args = parser.parse_args()
    try:
        report = audit(args.range)
        print(json.dumps(report, indent=2))
        sys.exit(1 if report["blocked"] else 0)
    except (subprocess.CalledProcessError, ValueError, KeyError) as exc:
        print("Publication check unavailable: " + (str(exc) if not isinstance(exc, subprocess.CalledProcessError)
              else "Git verification failed; check the refs, origin and common history"), file=sys.stderr)
        sys.exit(2)
