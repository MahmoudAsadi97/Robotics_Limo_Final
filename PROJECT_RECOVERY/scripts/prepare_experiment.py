"""Reserve a new experiment record without acquiring data or activating hardware."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", help="unique EXP_ identifier")
    parser.add_argument("--phase", choices=range(12), type=int, required=True)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--kind", choices=("offline", "synthetic", "supervised-physical"), required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]

    def git(*argv):
        return subprocess.check_output(["git", "-C", str(root), *argv], text=True).strip()

    if git("branch", "--show-current") != "Mahmoud_Dev" or git("remote", "get-url", "origin") != (
        "https://github.com/mahmoud-oscar-tofa/limo_nav.git"
    ):
        parser.error("check branch and origin")
    if not re.fullmatch(r"EXP_[A-Za-z0-9][A-Za-z0-9_-]*", args.id) or not args.objective.strip():
        parser.error("supply a unique EXP_ identifier and objective")
    folder = root / "PROJECT_RECOVERY" / "experiments" / args.id
    status = git("status", "--short", "--branch")
    folder.mkdir()
    metadata = dict(id=args.id, kind=args.kind, phase=args.phase, objective=args.objective,
                    date_utc=datetime.now(timezone.utc).isoformat(), base=git("rev-parse", "HEAD"),
                    status_at_reservation=status, approval=None, execution="not started")
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(folder)
