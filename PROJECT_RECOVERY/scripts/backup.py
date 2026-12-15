"""Pack or verify the source and compact evidence in the authorized working checkout."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile

EXPECTED_REMOTE = "https://github.com/mahmoud-oscar-tofa/limo_nav.git"
SMALL_FORMATS = {".md", ".py", ".csv", ".txt", ".json", ".jsonl", ".yaml", ".yml", ".sh", ".env", ".log"}


def git(*args):
    return subprocess.check_output(["git", *args]).decode().strip()


def eligible(name):
    parts = PurePosixPath(name).parts
    if not parts or ".." in parts or parts[0] == "/" or ".git" in parts or "__pycache__" in parts:
        return False
    if len(parts) == 1:
        return name in {"AGENTS.md", "README.md", ".gitignore"}
    if name == "PROJECT_RECOVERY/analysis/edge_latency.png":
        return True
    if (parts[:2] == ("PROJECT_RECOVERY", "experiments") and len(parts) >= 4
            and parts[2] in {"EXP_SHADOW_014", "EXP_TARGET_019", "EXP_STREAM_021"}
            and parts[-1] in {"scan.stderr", "camera.stderr", "policy.stderr", "policy.stdout", "detector.stderr"}):
        return True
    if (parts[:3] == ("PROJECT_RECOVERY", "experiments", "EXP_RGB_STREAM_016")
            and parts[-1] in {"stream.stderr", "qvga30.stderr", "vga15.stderr", "vga30.stderr"}):
        return True
    if (parts[:3] == ("PROJECT_RECOVERY", "experiments", "EXP_SCAN_009")
            and parts[-1] in {"scan-profile.png", "scan-profile-wheel-reference.png"}):
        return True
    extension = PurePosixPath(name).suffix
    if extension in {".patch", ".sha256", ".c", ".h"} and parts[:2] == ("PROJECT_RECOVERY", "experiments"):
        return True
    return (parts[0] in {"code", "testing", "docs", "PROJECT_RECOVERY", ".github"}
            and extension in SMALL_FORMATS and (extension != ".env" or name.endswith(".example.env")))


def create(destination):
    root = Path(git("rev-parse", "--show-toplevel"))
    if git("branch", "--show-current") != "Mahmoud_Dev" or git("remote", "get-url", "origin") != EXPECTED_REMOTE:
        raise ValueError("unexpected source branch or remote")
    if destination.resolve() == root or root in destination.resolve().parents:
        raise ValueError("choose a new destination outside the checkout")
    names = subprocess.check_output(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"]).decode().split("\0")
    manifest = dict(base=git("rev-parse", "HEAD"), branch="Mahmoud_Dev", remote=EXPECTED_REMOTE, sha256={})
    with tarfile.open(destination, "x:gz") as archive:
        for name in sorted(set(filter(eligible, names))):
            path = root / name
            if not path.is_file() or path.is_symlink() or path.resolve().relative_to(root).as_posix() != name:
                raise ValueError("missing or nonregular source: " + name)
            if path.stat().st_size > 8 * 1024**2:
                raise ValueError("put large artifact in external manifest: " + name)
            data = path.read_bytes()
            info = archive.gettarinfo(str(path), arcname="source/" + name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
            manifest["sha256"][name] = hashlib.sha256(data).hexdigest()
        data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    return verify(destination)


def verify(path):
    with tarfile.open(path, "r:gz") as archive:
        files = archive.getmembers()
        if len(files) != len({f.name for f in files}) or any(not f.isfile() or f.size > 8 * 1024**2 for f in files):
            raise ValueError("invalid or duplicate member")
        manifest = json.load(archive.extractfile("manifest.json"))
        if set(archive.getnames()) != {"source/" + name for name in manifest["sha256"]} | {"manifest.json"}:
            raise ValueError("snapshot membership differs from manifest")
        for name, digest in manifest["sha256"].items():
            if not eligible(name) or hashlib.sha256(archive.extractfile("source/" + name).read()).hexdigest() != digest:
                raise ValueError("invalid member: " + name)
    return dict(base=manifest["base"], files=len(manifest["sha256"]), archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("create", "verify"))
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps((create if args.operation == "create" else verify)(args.archive)))
