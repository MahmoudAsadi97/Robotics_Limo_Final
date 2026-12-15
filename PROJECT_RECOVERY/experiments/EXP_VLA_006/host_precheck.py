"""Read-only preflight for a separately approved EXP_VLA_006 on the target Jetson."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IMAGES = (
    "sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401",
    "sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305",
)
APPROVAL = "Yes, I approve EXP_VLA_006; I’m beside the robot, ready to supervise, and the area is clear."
ROBOT_DEVICES = {"/dev/video0", "/dev/ttyTHS0"}
CONTROLLERS = re.compile(r"limo_base|orbbec|ydlidar|collision_monit|controller_mana|nav2_controller|cmd_vel_guard|teleop|twist_mux|v4l2_camera|usb_cam", re.I)


def command(*args, expected=(0,)):
    result = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=10)
    if result.returncode not in expected:
        raise RuntimeError(f"{args[0]} returned {result.returncode}: {result.stderr.strip()[:400]}")
    return result


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_fixture(fixture):
    relative = HERE.relative_to(ROOT)
    required = {str(relative / n) for n in ("camera.sh", "run_compute.sh", "compute.py", "run_stages.py")}
    pins = fixture.get("source_sha256", {})
    if fixture.get("passed") is not True or not required.issubset(pins):
        raise ValueError("fixture failed or lacks camera, compute or orchestration source hashes")
    mismatches = []
    for name, digest in pins.items():
        path = (ROOT / name).resolve(strict=True)
        if Path(name).is_absolute() or ROOT not in path.parents or sha(path) != digest:
            mismatches.append(name)
    return mismatches


def overlaps_robot_mount(source):
    source = Path(source).resolve()
    return any(source == Path(dev) or source in Path(dev).parents for dev in ROBOT_DEVICES)


def running_containers():
    ids = command("docker", "ps", "-q").stdout.split()
    if not ids:
        return []
    template = ('{"id":"{{.Id}}","name":{{json .Name}},"privileged":{{json .HostConfig.Privileged}},'
                '"devices":{{json .HostConfig.Devices}},"rules":{{json .HostConfig.DeviceCgroupRules}},'
                '"mounts":[{{range $i, $m := .Mounts}}{{if $i}},{{end}}{{json $m.Source}}{{end}}]}')
    rows = []
    for line in command("docker", "inspect", "--format", template, *ids).stdout.splitlines():
        obj = json.loads(line)
        devs = [x["PathOnHost"] for x in obj["devices"] or []]
        overlap = [str(x) for x in devs + obj["mounts"] if overlaps_robot_mount(x)]
        broad_rules = [s for s in obj["rules"] or [] if re.match(r"^(?:a |c (?:\*|81|238):)", s)]
        rows.append(dict(name=obj["name"], id=obj["id"], privileged=obj["privileged"],
                         conflicting_mounts=overlap, conflicting_rules=broad_rules))
    return rows


def precheck(live, expected_host):
    approval = json.loads((live / "approval.json").read_text())
    fixture = json.loads((HERE / "fixture/result.json").read_text())
    fixture_mismatches = verify_fixture(fixture)
    video = Path("/dev/video0")
    device = video.stat()
    sysdev = Path("/sys/class/video4linux/video0").resolve(strict=True)
    usb = next(p for p in sysdev.parents if (p / "idVendor").is_file() and (p / "idProduct").is_file())
    sysval = lambda directory, name: (directory / name).read_text().strip()
    image_ids = [command("docker", "image", "inspect", "--format", "{{.Id}}", pin).stdout.strip() for pin in IMAGES]
    owner = command("fuser", *sorted(ROBOT_DEVICES), expected=(0, 1))
    containers = running_containers()
    processes = command("ps", "-eo", "pid=,comm=").stdout.splitlines()
    matches = [line.strip() for line in processes if CONTROLLERS.search(line)]
    units = command("systemctl", "list-units", "--type=service", "--state=running", "--no-legend",
                    "--no-pager", "limo*", "*orbbec*", "*ydlidar*", "*teleop*", "*cmd*guard*", "*collision*").stdout.strip()
    branch = command("git", "branch", "--show-current").stdout.strip()
    remote = command("git", "remote", "get-url", "origin").stdout.strip()
    git_root = Path(command("git", "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    host = os.uname().nodename
    ssh = bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_CLIENT"))
    free = shutil.disk_usage(live).free
    devno = [os.major(device.st_rdev), os.minor(device.st_rdev)]
    product = [sysval(usb, "idVendor"), sysval(usb, "idProduct")]
    idx, name = sysval(sysdev, "index"), sysval(sysdev, "name")
    checks = dict(approval=approval.get("experiment") == "EXP_VLA_006" and approval.get("supervisor_reply") == APPROVAL
                  and sha(HERE / "proposal.md") == approval.get("proposal_sha256"),
                  fixture=not fixture_mismatches, images=image_ids == list(IMAGES),
                  workspace=git_root == ROOT and branch == "Mahmoud_Dev" and remote == "https://github.com/mahmoud-oscar-tofa/limo_nav.git",
                  host=host == expected_host and ssh, storage=free > 1024**2,
                  camera=not video.is_symlink() and stat.S_ISCHR(device.st_mode) and devno == [81, 0]
                  and product == ["2bc5", "0557"] and idx == "0" and name.startswith("Dabai DC1"),
                  owners=owner.returncode == 1 and not owner.stdout.strip() and not owner.stderr.strip(),
                  controllers=not matches and not units and not any(
                      c["privileged"] or c["conflicting_mounts"] or c["conflicting_rules"] for c in containers))
    return dict(passed=all(checks.values()), checks=checks, host=host, ssh_session=ssh, branch=branch,
                git_root=str(git_root), remote=remote, git_head=command("git", "rev-parse", "HEAD").stdout.strip(),
                free_bytes=free, camera_name=name, camera_index=idx, device_major_minor=devno, usb_vid_pid=product,
                fuser_exit=owner.returncode, owner_pids=owner.stdout.strip(), fuser_errors=owner.stderr.strip(),
                matching_processes=matches, matching_services=units, containers=containers, image_ids=image_ids,
                fixture_sha256=sha(HERE / "fixture/result.json"), source_mismatches=fixture_mismatches,
                approval_sha256=sha(live / "approval.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path)
    parser.add_argument("--host", required=True, help="host named in the approved proposal")
    args = parser.parse_args()
    live = args.live.resolve(strict=True)
    if live.parent != HERE or not live.name.startswith("live-") or not live.is_dir():
        parser.error("expected the experiment's existing live attempt directory")
    with (live / "host-precheck.json").open("x") as dest:
        try:
            result = precheck(live, args.host)
        except (OSError, ValueError, KeyError, RuntimeError, StopIteration, subprocess.TimeoutExpired) as exc:
            result = dict(passed=False, error=str(exc))
        result["checked_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        json.dump(result, dest, indent=2)
        dest.write("\n")
    print(json.dumps({k: result[k] for k in ("passed", "checks", "error") if k in result}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
