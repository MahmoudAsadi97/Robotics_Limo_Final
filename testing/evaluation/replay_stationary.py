"""Replay the archived YOLO26n export on saved, labeled images using CPU ONNX Runtime.

Preprocessing and scoring functions adapted from the supplied former project
testing/evaluation/score_stationary_objects.py. See REFERENCE_INVENTORY.md.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort

MODEL_HASH = "43449de95b7c7ccf81203966c61f482c57e9c3e40982603af84bd728e08be5bc"
CLASSES = {"bottle": 39, "chair": 56, "cup": 41}
DIRECTIONS = ("left", "center", "right", "absent")

def letterbox(image):
    height, width = image.shape[:2]
    ratio = 320 / max(height, width)
    w, h = max(1, round(width * ratio)), max(1, round(height * ratio))
    left, top = (320 - w) // 2, (320 - h) // 2
    padded = np.full((320, 320, 3), 114, dtype=np.uint8)
    padded[top:top+h, left:left+w] = cv2.resize(image, (w, h))
    rgb_chw = padded[:, :, ::-1].transpose(2, 0, 1)
    return np.ascontiguousarray(rgb_chw[None], dtype=np.float32) / 255, (left, top, w, h)


def positions(rows, region):
    if rows.ndim != 2 or rows.shape[1] != 84 or not np.isfinite(rows).all():
        raise ValueError("Unexpected YOLO26n detector output")
    left, top, width, height = region
    found = {}
    for row in rows:
        scores = row[4:]
        label = int(scores.argmax())
        confidence = float(scores[label])
        if confidence < 0.5 or label not in CLASSES.values():
            continue
        x1, y1, x2, y2 = row[:4]
        x1, x2 = max(x1, left), min(x2, left + width)
        if x1 >= x2 or max(y1, top) >= min(y2, top + height):
            continue
        center = ((x1 + x2) / 2 - left) / width
        direction = DIRECTIONS[min(2, int(3 * center))]
        if label not in found or confidence > found[label][1]:
            found[label] = (direction, confidence)
    return found



def replay(model, scenes_root):
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    if digest != MODEL_HASH:
        raise ValueError("unexpected detector weights")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
    members = Path(__file__).resolve().parents[2] / "PROJECT_RECOVERY/evidence/references/members.csv"
    paths = []
    with members.open(newline="") as stream:
        for record in csv.DictReader(stream):
            _, sep, relative = record["member"].partition("/Mahmoud_Files/limo_nav/results/")
            if sep and relative.startswith("cup-") and Path(relative).name in {"labels.json", "frame.jpg"}:
                path = scenes_root / relative
                if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
                    raise ValueError(f"{path}: archived scene digest mismatch")
                if path.name == "labels.json":
                    paths.append(path)
    if len(paths) != 8:
        raise ValueError("incomplete eight-scene reference inventory")
    rows = []
    for path in sorted(paths):
        labels = json.loads(path.read_text())
        frame = path.with_name("frame.jpg")
        image = cv2.imread(str(frame))
        if image is None:
            raise ValueError("missing or unreadable image: " + str(frame))
        batch, region = letterbox(image)
        detections = session.run(["detections"], {"images": batch})[0][0]
        if detections.ndim != 2 or detections.shape[1] != 84 or not np.isfinite(detections).all():
            raise ValueError("invalid YOLO26n detections")
        found = positions(detections, region)
        for target, expected in labels["expected"].items():
            if expected not in DIRECTIONS:
                raise ValueError("invalid bearing")
            bearing, score = found.get(CLASSES[target], ("absent", None))
            rows.append(dict(scene=str(path.parent.relative_to(scenes_root)), target=target,
                             frame_sha256=hashlib.sha256(frame.read_bytes()).hexdigest(),
                             expected=expected, predicted=bearing, confidence=score,
                             correct=expected == bearing))
    if not rows:
        raise ValueError("no labeled cup frames")
    return dict(model_sha256=digest, provider="CPUExecutionProvider", onnxruntime=ort.__version__,
                opencv=cv2.__version__, threshold=0.5, samples=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("scenes", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.model, args.scenes), indent=2, allow_nan=False))
