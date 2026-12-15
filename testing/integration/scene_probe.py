"""One frame, user-supplied object descriptions, raw proposals only. No robot interface."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

ENGINES = {
    'b88716868d4f844a212f624918411236cbceb55ad6af5ff882ff468c0bce9bc6',
    'e5df2135db5ec32f8ed804d9a5f8ee9e287bc94c5bca5edfb71ed945f88b9eac',
}
REVISION = 'cbc355fb364588351c5d51c7f74465e8e7ec6f72'
THRESHOLD = .10


def prompts(values):
    queries = [' '.join(q.split()) for q in values]
    if (not 1 <= len(queries) <= 12 or any(not 1 <= len(q) <= 64 for q in queries)
            or len(set(q.casefold() for q in queries)) != len(queries)):
        raise ValueError('supply 1–12 distinct short object descriptions')
    return queries


def proposals(queries, predictions, threshold=THRESHOLD):
    rows = []
    for label, score, box in predictions:
        if not (0 <= label < len(queries) and 0 <= score <= 1 and all(map(math.isfinite, box))):
            raise ValueError('invalid prediction')
        x, y, u, v = [max(0, min(limit, n)) for n, limit in zip(box, (640, 480, 640, 480))]
        if score >= threshold and u-x >= 12 and v-y >= 12:
            rows.append(dict(query=queries[label], score=score, xyxy=[x, y, u, v]))
    return sorted(rows, key=lambda row: -row['score'])


def artifacts():
    from compute import check_isolation
    check_isolation()
    engine = hashlib.sha256(Path('/engine.plan').read_bytes()).hexdigest()
    revision = Path('/cache/models--google--owlvit-base-patch32/refs/main').read_text().strip()
    if engine not in ENGINES or revision != REVISION:
        raise ValueError('unreviewed model artifacts')
    return engine, revision


def infer(queries):
    engine, revision = artifacts()
    data = sys.stdin.buffer.read(640*480*3 + 1)
    if len(data) != 640*480*3:
        raise ValueError('expected one complete RGB8 image')
    from PIL import Image
    import torch
    from nanoowl.owl_predictor import OwlPredictor
    with torch.inference_mode():
        model = OwlPredictor('google/owlvit-base-patch32', image_encoder_engine='/engine.plan')
        image = Image.frombytes('RGB', (640, 480), data)
        torch.cuda.synchronize()
        start = time.monotonic()
        result = model.predict(image=image, text=queries, text_encodings=model.encode_text(queries),
                               threshold=THRESHOLD, pad_square=False)
        rows = proposals(queries, zip(result.labels.tolist(), result.scores.tolist(), result.boxes.tolist()))
        torch.cuda.synchronize()
        elapsed = time.monotonic() - start
    return dict(queries=queries, threshold=THRESHOLD, proposals=rows, revision=revision,
                engine=engine, rgb_sha256=hashlib.sha256(data).hexdigest(), first_query_s=elapsed)


def watch(stream):
    import gc
    import numpy as np
    engine, revision = artifacts()
    from PIL import Image
    import torch
    from nanoowl.owl_predictor import OwlPredictor
    source = sys.stdin.buffer
    slot = os.getenv('LIMO_FRAME_SLOT') == '/frame.rgb'
    if slot and (Path('/frame.rgb').stat().st_size != 640*480*3
                 or not os.statvfs('/frame.rgb').f_flag & os.ST_RDONLY):
        raise RuntimeError('Expected a read-only 640x480 RGB slot')
    collection_start = 0.
    def report_gc(phase, info):
        nonlocal collection_start
        if info['generation']==2:
            if phase=='start':
                collection_start=time.monotonic()
            else:
                print(json.dumps(dict(event='vision_gc',ms=round(1000*(time.monotonic()-collection_start)))),
                      file=sys.stderr,flush=True)
    with torch.inference_mode():
        model = OwlPredictor('google/owlvit-base-patch32', image_encoder_engine='/engine.plan')
        # Complete a full collection of model-loading allocations before the
        # supervisor starts timing frames. Automatic collection stays enabled.
        gc.callbacks.append(report_gc)
        gc.collect()
        print(json.dumps(dict(ready=True, engine=engine, revision=revision,frame_slot=slot)), file=stream, flush=True)
        previous = None
        while True:
            header = source.readline(4096)
            if not header:
                return
            request = json.loads(header)
            queries = prompts(request['labels'] if slot else request)
            data = Path('/frame.rgb').read_bytes() if slot else source.read(640*480*3)
            if len(data) != 640*480*3:
                raise ValueError('incomplete RGB packet')
            if previous != queries:
                features = model.encode_text(queries)
                previous = queries
            started=time.monotonic()
            if slot:
                # Same RGB8 order, normalization, full-frame ROI and score
                # threshold as the pinned NanoOWL predict() implementation.
                prep=model.image_preprocessor
                pixels=torch.from_numpy(np.frombuffer(data,dtype=np.uint8).copy().reshape(480,640,3))
                tensor=pixels.permute(2,0,1)[None,...].to(prep.mean.device).type(prep.mean.dtype)
                tensor=prep(tensor,inplace=True)
                roi=torch.tensor([[0,0,640,480]],dtype=tensor.dtype,device=tensor.device)
                result=model.decode(model.encode_rois(tensor,roi,pad_square=False),features,.05)
            else:
                result = model.predict(image=Image.frombytes('RGB', (640, 480), data), text=queries,
                                       text_encodings=features, threshold=.05, pad_square=False)
            rows = proposals(queries, zip(result.labels.tolist(), result.scores.tolist(), result.boxes.tolist()), .05)
            reply=dict(rows=rows, digest=hashlib.sha256(data).hexdigest())
            if slot:
                reply.update(stamp_ns=request['stamp_ns'],prediction_ms=round(1000*(time.monotonic()-started),2))
            print(json.dumps(reply, allow_nan=False),
                  file=stream, flush=True)


if __name__ == '__main__':
    with os.fdopen(os.dup(1), 'w') as stream:
        os.dup2(2, 1)
        if sys.argv[1:] == ['--watch']:
            watch(stream)
        else:
            print(json.dumps(infer(prompts(sys.argv[1:])), allow_nan=False), file=stream)
