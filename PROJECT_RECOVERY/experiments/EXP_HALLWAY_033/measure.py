"""Recompute the fixed screenshot window from the local 032 viewer log, without images."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'testing/integration'))
from hallway import candidates, iou, queries

folder = Path(sys.argv[1])
session = json.loads((folder/'session.json').read_text())
start = round(session['started']*1e9)
target = queries('black box')
anchor = [255.625, 199.5703125, 312.1875, 243.046875]
times, scores, other, ms = [], [], [], []
digest = hashlib.sha256()
with (folder/'detections.jsonl').open('rb') as f:
    model = json.loads(next(f))
    for line in f:
        if not line.endswith(b'\n'):
            break
        item = json.loads(line)
        timestamp = int(item['stamp'])
        seconds = (timestamp-start)/1e9
        if seconds < 150:
            continue
        if seconds >= 210:
            break
        if item['prompts'] != target or item['generation'] != 1:
            raise ValueError('Different target history')
        rows = candidates(item['rows'], target, None, None)
        scores.append(max((r['score'] for r in rows if iou(r['box'], anchor) >= .5), default=0))
        other.append(max((r['score'] for r in rows if iou(r['box'], anchor) < .5), default=0))
        digest.update(line)
        times.append(timestamp)
        ms.append(item['ms'])
if not times or times[-1]-times[0] < 59e9 or any(a >= b for a,b in zip(times,times[1:])):
    raise ValueError('Incomplete or unordered records')
print(json.dumps(dict(revision=session['revision'], host=session['host'], started=session['started'],
    model=model, window_seconds=[150,210], anchor_xyxy=anchor, minimum_iou=.5, samples=len(times),
    first_ns=times[0], last_ns=times[-1], window_sha256=digest.hexdigest(),
    median_score=median(scores), median_round_trip_ms=median(ms),
    p95_round_trip_ms=sorted(ms)[(95*len(ms)-1)//100],
    thresholds=[dict(cut=cut, same_region=sum(s>=cut for s in scores),
                     elsewhere=sum(s>=cut for s in other)) for cut in (.10,.25,.30,.31,.35)],
    screenshot_matches=[str(t) for t,s,m in zip(times,scores,ms) if round(s,3)==.368 and m==79]),
    indent=2))
