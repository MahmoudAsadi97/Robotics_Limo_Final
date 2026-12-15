"""Offline measurements from decoded status packets. No serial access."""
import hashlib
import json
from pathlib import Path
import sys

raw = (Path(sys.argv[1])/'samples.jsonl').read_bytes()
rows = list(map(json.loads,raw.splitlines()))
report = dict(samples=len(rows),sha256=hashlib.sha256(raw).hexdigest())
for key in (0x211,0x221,0x311,0x321,0x322,0x323):
    pairs = [(t,bytes.fromhex(data)) for t,i,data in rows if i==key]
    times,values = zip(*pairs)
    report[hex(key)] = dict(hz=round((len(times)-1)/(times[-1]-times[0]),3),
                            max_gap_ms=round(1000*max(b-a for a,b in zip(times,times[1:])),3),
                            unique=len(set(values)))
    if key==0x211:
        report['volts']=sorted({int.from_bytes(v[2:4],'big')/10 for v in values})
print(json.dumps(report,indent=2))
