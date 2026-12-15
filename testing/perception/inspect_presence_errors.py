"""Find the labeled COCO instance closest to each admitted reserve detection."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

from cup_presence import iou


def diagnose(annotations, scores, metrics):
    data = json.loads(annotations.read_text())
    names = {r["id"]: r["name"] for r in data["categories"]}
    boxes = defaultdict(list)
    for ann in data["annotations"]:
        boxes[ann["image_id"]].append(ann)
    thresholds = json.loads(metrics.read_text())["thresholds"]
    findings = []
    with scores.open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["split"] != "reserve" or row["label"]:
                raise ValueError("this analysis requires a negative-only reserve")
            for mode, threshold in thresholds.items():
                det = row[mode]
                if det["score"] < threshold:
                    continue
                overlap, instance, label = max(
                    (iou(det["xyxy"], a["bbox"]), a["id"], names[a["category_id"]])
                    for a in boxes[row["image_id"]])
                findings.append(dict(image_id=row["image_id"], mode=mode, cup_score=det["score"],
                                     highest_annotation_iou=overlap, coco_annotation=instance,
                                     overlapping_class=label))
    return findings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("reserve_run", type=Path)
    args = parser.parse_args()
    digest = hashlib.sha256(args.annotations.read_bytes()).hexdigest()
    if digest != "e8c7f7908f1d7278341fae127d0da654f102f11bd7b21d8aeefa635b8c810b6f":
        raise ValueError("expected the official 2017 validation annotations")
    print(json.dumps(diagnose(args.annotations, args.reserve_run / "scores.jsonl",
                              args.reserve_run / "metrics.json"), indent=2, allow_nan=False))
