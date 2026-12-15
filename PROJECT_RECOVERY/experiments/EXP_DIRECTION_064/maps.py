"""Apply both corridor queries to six unmodified stationary maps from 060."""
from types import SimpleNamespace as Record
from pathlib import Path
import math
import sys
import json
import numpy as np
from verify import ROOT
from search_course import FreeSpace

def main():
    for t in ('183812','184042','184302','184655','184837','184916'):
        log,=ROOT.glob('20261215-'+t+'-*.log')
        text=log.read_text()
        assert 'Traceback' not in text and 'Exit 2' in text
        events=[json.loads(line.split(' ',1)[1]) for line in text.splitlines()
                if line.split(' ',1)[-1].startswith('{"event":')]
        result,=[r for r in events if r['event']=='route_result']
        assert result['devices_released'] and not result['mission_authorized']
        path=Path(result['report']).parent/'route.json'
        row=json.loads(path.read_text())
        assert row['stationary'] and not row['motor_access'] and row['unit']=='LM-003520'
        g=row['grid']
        x,y,a=g['origin']
        origin=Record(position=Record(x=x,y=y),orientation=Record(x=0,y=0,z=math.sin(a/2),w=math.cos(a/2)))
        info=Record(origin=origin,resolution=g['resolution'],width=g['width'],height=g['height'])
        grid=FreeSpace(Record(info=info,header=Record(frame_id='map'),data=g['cells']))
        saved=grid.cells.copy()
        p=row['home']
        full=grid.clear(p,p)
        ahead=grid.clear(p,p,straight=True)
        assert not full
        if row['search_check']['before']['occupied']:
            assert not ahead
        assert np.array_equal(grid.cells,saved)
        print(t,path.parent.name,'full',full,'straight',ahead,'original center',row['search_check']['before']['center'])

if __name__=='__main__':
    main()
