"""One ONNX chair diagnostic on 640x480 RGB stdin; hardware-independent CPU process."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort

from prep import CLASSES, MODEL_HASH, letterbox


FIXTURE = '58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675'
THRESHOLDS = (0.20, 0.35, 0.50, 0.65, 0.80)
NMS_IOU = 0.50


def iou(a, b):
    area_a = (a[2]-a[0]) * (a[3]-a[1])
    area_b = (b[2]-b[0]) * (b[3]-b[1])
    intersection = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return intersection / (area_a + area_b - intersection)


def decode(rows, region):
    if rows.ndim != 2 or rows.shape[1] != 84 or not np.isfinite(rows).all():
        raise ValueError('malformed detector rows')
    left, top, w, h = region
    candidates = []
    for index, row in enumerate(rows):
        label = int(np.argmax(row[4:]))
        confidence = float(row[4+label])
        if label != CLASSES['chair'] or confidence < THRESHOLDS[0]:
            continue
        x1, y1, x2, y2 = map(float, row[:4])
        coords = [(max(x1, left)-left)*640/w, (max(y1, top)-top)*480/h,
                  (min(x2, left+w)-left)*640/w, (min(y2, top+h)-top)*480/h]
        if coords[0] < coords[2] and coords[1] < coords[3]:
            bearing = ('left','center','right')[min(2, int(3*(coords[0]+coords[2])/1280))]
            candidates.append(dict(row=index, score=confidence, xyxy_px=coords, horizontal_third=bearing))
    kept = []
    for cand in sorted(candidates, key=lambda x: (-x['score'], x['row'])):
        if all(iou(cand['xyxy_px'], k['xyxy_px']) <= NMS_IOU for k in kept):
            kept.append(cand)
    return dict(model_rows=len(rows), pre_nms_rows_at_020=len(candidates), nms_iou=NMS_IOU,
                boxes_at_or_above_020=kept,
                counts={f'{score:.2f}':sum(k['score'] >= score for k in kept) for score in THRESHOLDS},
                primary_threshold=.50, class_id=CLASSES['chair'], class_name='chair')


def isolation():
    if os.geteuid() == 0 or set(os.listdir('/sys/class/net')) != {'lo'} or not os.statvfs('/').f_flag & os.ST_RDONLY:
        raise ValueError('invalid CPU isolation')
    allowed = {(1,3), (1,5), (1,7), (1,8), (1,9), (5,0), (5,2)}
    for node in Path('/dev').rglob('*'):
        info = node.lstat()
        if stat.S_ISCHR(info.st_mode) and (os.major(info.st_rdev), os.minor(info.st_rdev)) not in allowed:
            raise ValueError('unexpected device ' + str(node))


def fixture_decode_check():
    test = np.zeros((5,84), dtype=np.float32)
    test[:,:4] = [[0,0,50,80], [0,40,50,80], [240,200,310,270], [90,100,100,110], [0,0,30,10]]
    test[:,60] = [.9,.65,.36,.15,.8]
    out = decode(test, (0,40,320,240))
    assert out['counts']=={'0.20':2, '0.35':2, '0.50':1, '0.65':1, '0.80':1}
    assert out['boxes_at_or_above_020'][0]['xyxy_px']==[0,0,100,80]
    assert out['boxes_at_or_above_020'][1]['horizontal_third']=='right'


def main(mode):
    isolation()
    fixture_decode_check()
    if mode not in ('fixture','capture-approved'):
        raise ValueError('unknown mode')
    begin = time.monotonic_ns()
    model = Path('/detector.onnx')
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_HASH:
        raise ValueError('model pin mismatch')
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), opts, providers=['CPUExecutionProvider'])
    if session.get_providers() != ['CPUExecutionProvider']:
        raise ValueError('unexpected provider')
    img = np.zeros((480,640,3), dtype=np.uint8)
    batch, region = letterbox(img)
    decode(session.run(['detections'],{'images':batch})[0][0], region)
    ready = time.monotonic_ns()
    print(json.dumps(dict(event='detector_ready', ready_monotonic_ns=ready,
                          load_and_warm_ms=(ready-begin)/1e6)), file=sys.stderr, flush=True)
    raw = sys.stdin.buffer.read(640*480*3)
    received = time.monotonic_ns()
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != 640*480*3 or (digest == FIXTURE) != (mode == 'fixture'):
        raise ValueError('unexpected RGB input length/origin')
    start = time.monotonic_ns()
    rgb = np.frombuffer(raw,dtype=np.uint8).reshape((480,640,3))
    batch, region = letterbox(rgb[:,:,::-1])
    prep = time.monotonic_ns()
    rows = session.run(['detections'],{'images':batch})[0][0]
    infer = time.monotonic_ns()
    outputs = decode(rows, region)
    finish = time.monotonic_ns()
    return dict(event='chair_detections', mode=mode, model_sha256=MODEL_HASH, provider=session.get_providers(),
                onnxruntime=ort.__version__, opencv=cv2.__version__, input_rgb_sha256=digest, output=outputs,
                rgb_read_complete_monotonic_ns=received, started_monotonic_ns=start, finished_monotonic_ns=finish,
                timing_ms=dict(preprocess=(prep-start)/1e6, inference=(infer-prep)/1e6,
                               decode_nms=(finish-infer)/1e6, component_total=(finish-start)/1e6))


if __name__ == '__main__':
    print(json.dumps(main(sys.argv[1]), allow_nan=False),flush=True)
