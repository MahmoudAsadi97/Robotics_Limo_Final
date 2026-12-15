"""Private, read-only NanoOWL forward pass for black-box candidates on one RGB frame."""
import hashlib
import json
import os
from pathlib import Path
import sys
import numpy as np
from PIL import Image
import torch

sys.path.insert(0, '/worker')
from compute import check_isolation
from nanoowl.owl_predictor import OwlPredictor

ENGINE_SHA = 'e5df2135db5ec32f8ed804d9a5f8ee9e287bc94c5bca5edfb71ed945f88b9eac'
QUERIES = ['a black box', 'a black rectangular carrying case', 'a chair', 'a computer monitor']


def overlap(a,b):
    area = max(0, min(a[2],b[2])-max(a[0],b[0])) * max(0, min(a[3],b[3])-max(a[1],b[1]))
    return area / (max(0,(a[2]-a[0])*(a[3]-a[1])) + max(0,(b[2]-b[0])*(b[3]-b[1])) - area)


def load_model():
    engine = Path('/engine.plan')
    if hashlib.sha256(engine.read_bytes()).hexdigest() != ENGINE_SHA:
        raise ValueError('unexpected image encoder engine')
    predictor = OwlPredictor('google/owlvit-base-patch32', image_encoder_engine=str(engine))
    return predictor, predictor.encode_text(QUERIES)


def predict(model, payload):
    predictor, text_encodings = model
    img = Image.frombytes('RGB', (640,480), payload)
    pixels = np.asarray(img)
    pred = predictor.predict(image=img, text=QUERIES, text_encodings=text_encodings, threshold=.05, pad_square=False)
    rows = []
    for label, score, box in zip(pred.labels.tolist(), pred.scores.tolist(), pred.boxes.tolist()):
        if not np.isfinite(box).all() or not np.isfinite(score):
            raise ValueError('nonfinite detection')
        x0,y0,x1,y1 = np.clip(box,[0,0,0,0],[640,480,640,480]).tolist()
        if x1-x0 < 12 or y1-y0 < 12:
            continue
        x,y = (x1-x0)*.2,(y1-y0)*.2
        crop = pixels[int(y0+y):int(y1-y),int(x0+x):int(x1-x)]
        dark = float((crop.max(axis=2)<=85).mean())
        rows.append(dict(query=QUERIES[label], score=score, box=[x0,y0,x1,y1], dark_fraction=dark))
    rows.sort(key=lambda r:r['score'],reverse=True)
    kept = []
    for r in rows:
        if r['query'] in QUERIES[:2] and r['score'] >= .10 and r['dark_fraction'] >= .50:
            if any(overlap(r['box'], other['box']) > .5 and other['score'] >= r['score']
                   for other in rows if other['query'] in QUERIES[2:]):
                continue
            if all(overlap(r['box'], other['box']) <= .5 for other in kept):
                kept.append(r)
    return dict(rgb_sha256=hashlib.sha256(payload).hexdigest(), engine_sha256=ENGINE_SHA,
                hf_revision=Path('/cache/models--google--owlvit-base-patch32/refs/main').read_text().strip(),
                queries=QUERIES, detections=rows, candidates=kept,
                status={0:'missing',1:'single_candidate'}.get(len(kept),'ambiguous'))


def serve(output, resident):
    check_isolation()
    size = 640*480*3
    with torch.inference_mode():
        model = load_model()
        if resident:
            print('{"ready":true}', file=output, flush=True)
        while True:
            frame = sys.stdin.buffer.read(size if resident else size+1)
            if resident and not frame:
                return
            if len(frame) != size:
                raise ValueError('expected one complete RGB8 frame')
            print(json.dumps(predict(model, frame), allow_nan=False), file=output, flush=True)
            if not resident:
                return


if __name__ == '__main__':
    with os.fdopen(os.dup(1),'w') as stream:
        os.dup2(2,1)
        serve(stream, sys.argv[1:] == ['--resident'])
