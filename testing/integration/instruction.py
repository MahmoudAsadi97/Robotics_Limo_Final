"""Report-only object and language-policy evaluation on a supplied image."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'evaluation'))
sys.path.insert(0, str(HERE.parent / 'replay'))
from replay_stationary import CLASSES, MODEL_HASH, letterbox
from replay_gate import select_target


def boxes(rows, region):
    if rows.ndim != 2 or rows.shape[1] != 84 or not np.isfinite(rows).all():
        raise ValueError('unexpected detector output')
    left, top, width, height = region
    candidates = []
    for name, cls in CLASSES.items():
        rects, scores = [], []
        for row in rows:
            if row[4:].argmax() != cls or row[4+cls] < .50:
                continue
            x0, y0 = max(left, row[0]), max(top, row[1])
            x1, y1 = min(left+width, row[2]), min(top+height, row[3])
            if x1 <= x0 or y1 <= y0:
                continue
            rects.append([float(x0-left)/width, float(y0-top)/height,
                          float(x1-x0)/width, float(y1-y0)/height])
            scores.append(float(row[4+cls]))
        if not scores:
            continue
        pixel_rects = [[round(x*640), round(y*480), max(1, round(w*640)), max(1, round(h*480))]
                       for x,y,w,h in rects]
        indices = cv2.dnn.NMSBoxes(pixel_rects, scores, 0.0, .50)
        for index in np.asarray(indices).ravel():
            x, y, w, h = rects[index]
            cx = x + w/2
            side = ('left','center','right')[min(2, int(cx*3))]
            candidates.append(dict(name=name, score=scores[index], side=side,
                                   center_x=cx, xywh_normalized=[x,y,w,h]))
    return candidates


def color_evidence(frame, box):
    """Report dominant saturated red/blue in the middle half of a detection."""
    x,y,w,h = box
    height,width = frame.shape[:2]
    crop = frame[round((y+h*.25)*height):round((y+h*.75)*height),
                 round((x+w*.25)*width):round((x+w*.75)*width)]
    if min(crop.shape[:2]) < 8:
        return dict(color=None, fractions={})
    hue,sat,val = cv2.split(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV))
    vivid = (sat >= 90) & (val >= 55)
    fractions = dict(red=float(np.mean(vivid & ((hue <= 10) | (hue >= 170)))),
                     blue=float(np.mean(vivid & (hue >= 100) & (hue <= 130))))
    color = next((name for name, share in fractions.items() if share >= .70), None)
    return dict(color=color, fractions=fractions)


def evaluate(image, model, prompt):
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_HASH:
        raise ValueError('detector model digest mismatch')
    frame = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError('could not decode the supplied image')
    frame = cv2.resize(frame, (640, 480), interpolation=cv2.INTER_LINEAR)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
    digest = hashlib.sha256(rgb).hexdigest()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(model), opts, providers=['CPUExecutionProvider'])
    batch, region = letterbox(frame)
    candidates = boxes(session.run(['detections'], {'images': batch})[0][0], region)
    for candidate in candidates:
        evidence = color_evidence(frame, candidate['xywh_normalized'])
        candidate.update(color=evidence['color'], color_pixel_fractions=evidence['fractions'])
    status = select_target(prompt, candidates)
    result = dict(prompt=prompt, source_image_sha256=hashlib.sha256(image).hexdigest(),
                  rgb_sha256=digest, model_sha256=MODEL_HASH, candidates=candidates,
                  target_status=status, selected=None, policy=None, command_publications=0)
    if status != 'target_unique':
        return result
    result['selected'] = next(c for c in candidates if select_target(prompt,[c]) == 'target_unique')
    completed = subprocess.run(['bash', str(HERE/'policy.sh'), prompt], input=rgb,
                               stdout=subprocess.PIPE, check=True)
    policy = json.loads(completed.stdout)
    if policy['input_rgb_sha256'] != digest or policy['prompt'] != prompt:
        raise ValueError('policy and detector inputs differ')
    actions = np.asarray(policy['actions'])
    if actions.shape != (24, 2) or not np.isfinite(actions).all():
        raise ValueError('invalid LeLaN horizon')
    result['policy'] = policy
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--prompt', required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.image.read_bytes(), args.model, args.prompt), indent=2, allow_nan=False))
