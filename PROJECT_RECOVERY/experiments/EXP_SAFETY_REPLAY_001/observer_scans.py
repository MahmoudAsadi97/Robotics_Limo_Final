"""Reproduce the production scan payload check on eight archived LaserScan snapshots."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import zipfile

RECOVERY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RECOVERY / "scripts"))
import sensor_health


def check(archive_path):
    with (RECOVERY / "evidence/references/members.csv").open(newline="") as stream:
        samples = [r for r in csv.DictReader(stream)
                   if r["source"] == "backup" and r["member"].endswith("/scan.json")]
    if len(samples) != 8 or len({r["member"] for r in samples}) != len(samples):
        raise ValueError("the inventoried eight historical scans are required")

    rows = []
    with zipfile.ZipFile(archive_path) as archive:
        for record in sorted(samples, key=lambda r: r["member"]):
            raw = archive.read(record["member"])
            if hashlib.sha256(raw).hexdigest() != record["sha256"]:
                raise ValueError("scan hash mismatch: " + record["member"])
            s = json.loads(raw)
            sec, nanosec = divmod(s["stamp_ns"], 10**9)
            header = SimpleNamespace(stamp=SimpleNamespace(sec=sec, nanosec=nanosec), frame_id=s["frame_id"])
            fields = {k: s[k] for k in ("angle_min", "angle_max", "angle_increment", "range_min", "range_max")}
            scan = SimpleNamespace(header=header, **fields,
                                   ranges=[math.nan if v is None else v for v in s["ranges_m"]])
            row = sensor_health.sample("scan", scan, None, None, 0.0, math.pi)
            independent_count = sum(v is not None and math.isfinite(v) and s["range_min"] <= v <= s["range_max"]
                                    for v in s["ranges_m"])
            if row["in_range"] != independent_count or row["front_in_range"] != independent_count:
                raise ValueError("independent whole-scan count differs: " + record["member"])
            scene = PurePosixPath(record["member"]).parts[-3:-1]
            rows.append(dict(scene="/".join(scene), input_sha256=record["sha256"], stamp_ns=row["stamp_ns"],
                             frame_id=row["frame_id"], beams=row["beams"], in_range=row["in_range"],
                             recorded_nulls=s["ranges_m"].count(None), payload_ok=row["payload_ok"]))

    return dict(source="historical snapshots from the supplied backup",
                observer_sha256=hashlib.sha256(Path(sensor_health.__file__).read_bytes()).hexdigest(),
                total_scans=len(rows), passed_payload_checks=sum(r["payload_ok"] for r in rows),
                total_beams=sum(r["beams"] for r in rows), total_in_range=sum(r["in_range"] for r in rows),
                scans=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup_zip", type=Path)
    print(json.dumps(check(parser.parse_args().backup_zip), indent=2))
