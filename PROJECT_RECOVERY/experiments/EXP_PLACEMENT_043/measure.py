"""Summarize fixed time windows relative to the stationary viewer launch."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

folder = Path(sys.argv[1])
session = json.loads((folder/'session.json').read_text())
raw = (folder/'detections.jsonl').read_bytes()
model,*records = map(json.loads,raw.splitlines())
def elapsed(r):
    return int(r['stamp'])/1e9-session['started']

def hits(r):
    return [c for c in r['candidates'] if c['score']>=.31 and not c['conflict']]

matches = [r for r in records if hits(r)]
windows = []
for low,high in [(0,35),(35,42),(42,66),(66,70),(70,300)]:
    rows = [r for r in records if low<=elapsed(r)<high]
    best = [max(hits(r),key=lambda c:c['score']) for r in rows if hits(r)]
    depths = [c['range'] for c in best if 'range' in c]
    windows.append(dict(seconds=[low,high],frames=len(rows),hits=len(best),depths=len(depths),
                        median_range_m=median(depths) if depths else None,
                        median_score=median(c['score'] for c in best) if best else None))
ages = [r['frame_age_at_result_ms'] for r in records]
print(json.dumps(dict(source=session['revision'],model=model,sha256=hashlib.sha256(raw).hexdigest(),
    samples=len(records),window_s=[elapsed(records[0]),elapsed(records[-1])],
    matches=len(matches),match_span_s=[elapsed(matches[0]),elapsed(matches[-1])],
    median_age_ms=median(ages),over_250_ms=sum(t>250 for t in ages),
    raw_hits={q:sum(any(x['query']==q and x['score']>=.31 for x in r['rows']) for r in records)
              for q in records[0]['prompts'][:2]},windows=windows,
    released=json.loads((folder/'release.json').read_text())['passed']),indent=2))
