"""Summarize the operator's completed ten-second observer log without storing pixels."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

folder = Path(sys.argv[1])
session, before, release, end = [json.loads((folder/(p+'.json')).read_text())
                                 for p in ('session','before','release','end')]
data = (folder/'detections.jsonl').read_bytes()
model, *rows = map(json.loads, data.splitlines())
assert session['mode']=='hallway' and session['seconds']==10 and model['ready']
assert all(row['generation']==1 and row['prompts'][:2]==['a black box','a black rectangular carrying case']
           for row in rows)
scores = [max((r['score'] for r in row['rows'] if r['query'] in row['prompts'][:2]), default=0.)
          for row in rows]
ages = [r['frame_age_at_result_ms'] for r in rows]
print(json.dumps(dict(host=session['host'], revision=session['revision'], started=session['started'],
                      log_sha256=hashlib.sha256(data).hexdigest(), frames=len(rows), model=model,
                      precheck=before['passed'], released=release['passed'], ended=end['ended'],
                      frames_at_display_threshold=sum(s>=.31 for s in scores), highest_raw_score=max(scores),
                      median_age_ms=median(ages), over_250ms=sum(a>250 for a in ages)), indent=2))
