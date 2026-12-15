"""Fingerprint the selected scanner from cached sysfs and inspect potential device owners."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IMAGE = "sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401"
SUPERVISION = "Yes, I’m beside it, ready to supervise, the area is clear, and I can reach the local stop."
CONTROLLERS = re.compile(r"limo_base|ydlidar|collision_monit|controller_mana|nav2_controller|cmd_vel_guard|teleop|twist_mux", re.I)


def command(*args, expected=(0,)):
    result = subprocess.run(args, cwd=ROOT, timeout=10, text=True, capture_output=True)
    if result.returncode not in expected:
        raise RuntimeError(f"{args[0]} returned {result.returncode}: {result.stderr[:250]}")
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scanner_identity(alias):
    dev = alias.resolve(strict=True)
    ino = dev.stat()
    if not stat.S_ISCHR(ino.st_mode) or not re.fullmatch(r"ttyUSB\d+", dev.name):
        raise ValueError("LiDAR alias must refer to a USB serial character device")
    sysdev = (Path("/sys/class/tty") / dev.name).resolve(strict=True)
    usb = next(p for p in sysdev.parents if (p / "idVendor").is_file() and (p / "idProduct").is_file())
    sys_numbers = (sysdev / "dev").read_text().strip()
    if sys_numbers != f"{os.major(ino.st_rdev)}:{os.minor(ino.st_rdev)}":
        raise ValueError("sysfs character device differs from LiDAR device node")
    usb_node = Path("/dev/bus/usb") / f"{int((usb/'busnum').read_text()):03}" / f"{int((usb/'devnum').read_text()):03}"
    return dict(alias=str(alias), tty=str(dev), char_numbers=sys_numbers, gid=ino.st_gid,
                usb_node=str(usb_node), usb_port=usb.name, usb_vid=(usb/"idVendor").read_text().strip(),
                usb_pid=(usb/"idProduct").read_text().strip(), usb_model=(usb/"product").read_text().strip(),
                driver=(sysdev/"device/driver").resolve(strict=True).name)


def conflicting_containers(targets):
    ids = command("docker", "ps", "-q").stdout.split()
    if not ids:
        return []
    template = ('{"id":"{{.Id}}","name":{{json .Name}},"privileged":{{json .HostConfig.Privileged}},'
                '"devices":{{json .HostConfig.Devices}},"rules":{{json .HostConfig.DeviceCgroupRules}},'
                '"mounts":[{{range $i, $m := .Mounts}}{{if $i}},{{end}}{{json $m.Source}}{{end}}]}')
    device_numbers = {f"{os.major(p.stat().st_rdev)}:{os.minor(p.stat().st_rdev)}" for p in targets}
    conflicts = []
    for line in command("docker", "inspect", "--format", template, *ids).stdout.splitlines():
        obj = json.loads(line)
        paths = [Path(p).resolve() for p in obj["mounts"] + [d["PathOnHost"] for d in obj["devices"] or []]]
        overlap = [str(p) for p in paths if any(p == q or p in q.parents for q in targets)]
        rules = []
        for rule in obj["rules"] or []:
            kind, numbers, _ = rule.split()
            if kind not in {"a", "c"}:
                continue
            if any(all(a == "*" or a == b for a, b in zip(numbers.split(":"), v.split(":")))
                   for v in device_numbers):
                rules.append(rule)
        if obj["privileged"] or overlap or rules:
            conflicts.append(dict(id=obj["id"], name=obj["name"], privileged=obj["privileged"],
                                  mounts=overlap, rules=rules))
    return conflicts


def precheck(live, expected_host):
    approval_file = live / "approval.json"
    approval = json.loads(approval_file.read_text())
    fixture_file = HERE / "fixture/verification.json"
    fixture = json.loads(fixture_file.read_text())
    pins = fixture.get("source_sha256", {})
    required = {str((HERE/n).relative_to(ROOT)) for n in ("run.sh", "isolation.py", "observe.py")}
    mismatches = []
    for key, pin in pins.items():
        path = (ROOT/key).resolve(strict=True)
        if Path(key).is_absolute() or ROOT not in path.parents or digest(path) != pin:
            mismatches.append(key)
    scanner = scanner_identity(Path("/dev/ydlidar"))
    targets = [Path(p).resolve(strict=True) for p in (scanner["tty"], scanner["usb_node"], "/dev/ttyTHS0")]
    owners = command("fuser", *(str(p) for p in targets), expected=(0, 1))
    containers = conflicting_containers(targets)
    matches = [s.strip() for s in command("ps", "-eo", "pid=,comm=").stdout.splitlines() if CONTROLLERS.search(s)]
    active = command("systemctl", "list-units", "--type=service", "--state=running", "--no-legend", "--no-pager",
                     "limo*", "*ydlidar*", "*teleop*", "*cmd*guard*", "*collision*").stdout.strip()
    top = Path(command("git", "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    remote = command("git", "remote", "get-url", "origin").stdout.strip()
    branch = command("git", "branch", "--show-current").stdout.strip()
    host = os.uname().nodename
    ssh = bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_CLIENT"))
    image = command("docker", "image", "inspect", "--format", "{{.Id}}", IMAGE).stdout.strip()
    free = shutil.disk_usage(live).free
    checks = dict(approval=approval.get("experiment") == "EXP_SCAN_007" and approval.get("permission") == "do it"
                  and approval.get("supervisor_reply") == SUPERVISION and approval.get("proposal_sha256") == digest(HERE/"proposal.md"),
                  rehearsal=fixture.get("passed") is True and required.issubset(pins) and not mismatches,
                  workspace=top == ROOT and branch == "Mahmoud_Dev" and remote == "https://github.com/mahmoud-oscar-tofa/limo_nav.git",
                  ssh_host=ssh and host == expected_host, image=image == IMAGE, free_space=free > 1024**2,
                  scanner_identity=scanner["usb_port"] == "1-2.4" and scanner["usb_vid"] == "10c4" and
                  scanner["usb_pid"] == "ea60" and scanner["driver"] == "cp210x",
                  owners=owners.returncode == 1 and not owners.stdout.strip() and not owners.stderr.strip(),
                  controllers=not matches and not active and not containers)
    return dict(passed=all(checks.values()), checks=checks, host=host, ssh_session=ssh, git_root=str(top),
                branch=branch, git_head=command("git", "rev-parse", "HEAD").stdout.strip(), remote=remote, image=image,
                scanner=scanner, free_bytes=free, fuser_exit=owners.returncode, owner_pids=owners.stdout.strip(),
                owner_diagnostics=owners.stderr.strip(), matching_processes=matches, active_services=active,
                conflicting_containers=containers, fixture_sha256=digest(fixture_file), source_mismatches=mismatches,
                approval_sha256=digest(approval_file))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path)
    parser.add_argument("--host", required=True)
    opts = parser.parse_args()
    live = opts.live.resolve(strict=True)
    if live.parent != HERE or not live.name.startswith("live-") or not live.is_dir():
        parser.error("select this experiment's existing live attempt directory")
    with (live/"host-precheck.json").open("x") as out:
        try:
            result = precheck(live, opts.host)
        except (OSError, KeyError, ValueError, RuntimeError, StopIteration, subprocess.TimeoutExpired) as exc:
            result = dict(passed=False, error=str(exc))
        result["checked_utc"] = datetime.now(timezone.utc).isoformat()
        json.dump(result, out, indent=2)
        out.write("\n")
    print(json.dumps({key:result[key] for key in ("passed", "checks", "error") if key in result}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
