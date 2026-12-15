"""Image-level cup admission experiment with CPU ONNX Runtime. No ROS interfaces."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time


GRID = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
MODES = ("full", "full_and_tiles")


def window_starts(size):
    last = max(0, size - 320)
    return sorted(set(range(0, last + 1, 160)).union((last,)))


def best_box(rows, region, dims, offset, cup):
    import numpy as np

    if rows.ndim != 2 or rows.shape[1] != 84 or not np.isfinite(rows).all():
        raise ValueError("unexpected detector output")
    selected = rows[rows[:, 4:].argmax(axis=1) == cup]
    left, top, padded_w, padded_h = region
    height, width = dims
    for i in np.argsort(-selected[:, 4 + cup]):
        row = selected[i]
        x1, y1, x2, y2 = row[:4]
        x1, x2 = max(x1, left), min(x2, left + padded_w)
        y1, y2 = max(y1, top), min(y2, top + padded_h)
        if x1 >= x2 or y1 >= y2:
            continue
        x, y = offset
        box = [x + (x1 - left) * width / padded_w, y + (y1 - top) * height / padded_h,
               x + (x2 - left) * width / padded_w, y + (y2 - top) * height / padded_h]
        return dict(score=float(row[4 + cup]), xyxy=list(map(float, box)), offset=list(offset))
    return dict(score=0.0, xyxy=None, offset=list(offset))


def iou(box, annotation):
    if box is None:
        return 0.0
    x, y, w, h = annotation
    ix = max(0., min(x + w, box[2]) - max(x, box[0]))
    iy = max(0., min(y + h, box[3]) - max(y, box[1]))
    intersection = ix * iy
    return intersection / (w * h + (box[2] - box[0]) * (box[3] - box[1]) - intersection)


def freeze(calibration, mode):
    qualified = []
    for threshold in GRID:
        positives = [r for r in calibration if r[mode]["score"] >= threshold]
        if all(r["label"] for r in positives):
            qualified.append((len(positives), threshold))
    return max(qualified)[1] if qualified else 1.01


def metrics(rows, mode, threshold):
    admitted = [r for r in rows if r[mode]["score"] >= threshold]
    tp = sum(r["label"] for r in admitted)
    fp = len(admitted) - tp
    npos = sum(r["label"] for r in rows)
    located = [r[mode]["max_box_iou"] for r in admitted if r["label"] and r[mode]["max_box_iou"] is not None]
    return dict(threshold=threshold, n=len(rows), tp=tp, fp=fp, fn=npos - tp, tn=len(rows) - npos - fp,
                precision=tp / len(admitted) if admitted else None, recall=tp / npos if npos else None,
                localized_admitted_positives=sum(x >= 0.5 for x in located) if located else None)


class Detector:
    def __init__(self, path):
        import cv2
        import onnxruntime as ort

        # Use the same preprocessing, class map and weight identity as the prior replay.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation"))
        from replay_stationary import CLASSES, MODEL_HASH, letterbox

        if hashlib.sha256(path.read_bytes()).hexdigest() != MODEL_HASH:
            raise ValueError("archived detector digest differs")
        cv2.setNumThreads(1)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.letterbox = letterbox
        self.cup = CLASSES["cup"]

    def region(self, view, offset):
        data, content = self.letterbox(view)
        rows = self.session.run(["detections"], {"images": data})[0][0]
        return best_box(rows, content, view.shape[:2], offset, self.cup)

    def score(self, image, boxes):
        started = time.monotonic()
        whole = self.region(image, (0, 0))
        best = whole
        height, width = image.shape[:2]
        count = 1
        for y in window_starts(height):
            for x in window_starts(width):
                crop = image[y:y+320, x:x+320]
                if crop.shape == image.shape:
                    continue
                candidate = self.region(crop, (x, y))
                count += 1
                if candidate["score"] > best["score"]:
                    best = candidate
        for candidate in (whole, best):
            candidate["max_box_iou"] = None
            if boxes is not None:
                candidate["max_box_iou"] = max((iou(candidate["xyxy"], b) for b in boxes), default=0.0)
        return dict(full=whole, full_and_tiles=best, calls=count, elapsed_s=time.monotonic() - started)


def robot_samples(directory):
    if (directory / "cases.json").is_file():
        rows = json.loads((directory / "cases.json").read_text())
        paths = [directory / "inputs" / (r["scene"] + ".jpg") for r in rows]
    else:
        recovery = Path(__file__).resolve().parents[2] / "PROJECT_RECOVERY" / "experiments"
        prior = recovery / "EXP_EDGE_20261211_LELAN" / "historical-cup" / "predictions.json"
        rows = json.loads(prior.read_text())
        paths = [directory / r["source_member"] for r in rows]
    samples = []
    for r, path in zip(rows, paths):
        if r["mirrored"] or r["archive_label"] not in ("absent", "left", "center", "right"):
            raise ValueError("unexpected archival label or orientation")
        record = dict(image_id=r["scene"], split="robot", category=r["archive_label"],
                      label=r["archive_label"] != "absent")
        samples.append((record, path, r["image_sha256"], None, None))
    return samples


def infer(args):
    import cv2
    import onnxruntime as ort

    args.out.mkdir(parents=True, exist_ok=False)
    detector = Detector(args.model)
    manifest = json.loads((args.coco / "manifest.json").read_text())
    samples = [(dict(image_id=r["image_id"], split=r["split"], category=r["category"], label=r["label"]),
                args.coco / "images" / r["filename"], r["image_sha256"], r["cup_boxes_xywh"], (r["height"], r["width"]))
               for r in manifest["images"]]
    if args.robot:
        samples.extend(robot_samples(args.robot))
    if args.frozen_run:
        with (args.frozen_run / "scores.jsonl").open() as stream:
            prior = {json.loads(line)["image_sha256"] for line in stream}
        digests = {sample[2] for sample in samples}
        if len(samples) != 96 or len(digests) != 96 or digests & prior:
            raise ValueError("reserve must contain 96 new and distinct images")
        if any(s[0]["label"] or s[0]["split"] != "reserve" for s in samples):
            raise ValueError("reserve accepts annotated negatives only")
    rows = []
    with (args.out / "scores.jsonl").open("x") as stream:
        for record, path, digest, boxes, dims in samples:
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"{path.name}: image digest differs")
            image = cv2.imread(str(path), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
            if image is None or (dims and image.shape[:2] != dims):
                raise ValueError(f"{path.name}: decoded dimensions disagree")
            result = dict(**record, image_sha256=digest, **detector.score(image, boxes))
            stream.write(json.dumps(result, allow_nan=False) + "\n")
            stream.flush()
            rows.append(result)
    if args.frozen_run:
        thresholds = json.loads((args.frozen_run / "metrics.json").read_text())["thresholds"]
        report = dict(thresholds=thresholds, metrics={mode: metrics(rows, mode, thresholds[mode]) for mode in MODES})
    else:
        report = summarize(rows)
    report.update(provider=detector.session.get_providers(), onnxruntime=ort.__version__, opencv=cv2.__version__,
                  model_sha256=hashlib.sha256(args.model.read_bytes()).hexdigest())
    (args.out / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def summarize(rows):
    if len({r["image_sha256"] for r in rows}) != len(rows):
        raise ValueError("duplicated sample or split leakage")
    splits = {s: [r for r in rows if r["split"] == s] for s in ("calibration", "evaluation", "robot")}
    if any(not s for s in splits.values()):
        raise ValueError("missing split")
    thresholds = {mode: freeze(splits["calibration"], mode) for mode in MODES}
    outcomes = {}
    for split, samples in splits.items():
        outcomes[split] = {
            mode: {"fixed": metrics(samples, mode, 0.5), "selected": metrics(samples, mode, thresholds[mode])}
            for mode in MODES
        }
    return dict(thresholds=thresholds, metrics=outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--coco", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--robot", type=Path)
    source.add_argument("--frozen-run", type=Path, help="check an independent negative reserve at existing thresholds")
    parser.add_argument("--out", type=Path, required=True)
    infer(parser.parse_args())
