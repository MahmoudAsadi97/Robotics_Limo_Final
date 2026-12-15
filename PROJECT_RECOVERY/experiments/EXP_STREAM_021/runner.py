"""Run finite 021 sensor sampling, with pixels confined to local pipes and process memory."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time

from source import build, evaluate, EXP, HERE, SHADOW, PINS

sys.path.insert(0,str(SHADOW))
shared = runpy.run_path(str(SHADOW/'run.py'))
save, clocks, lines, utc = [shared[k] for k in ('save','clocks','lines','utc')]
SIZE = 640*480*3
REPLAY = SHADOW/'live-20261211T122108Z-lsk8wmja/scan.json'

class Session:
    def __init__(self, mode, evidence, stage):
        self.mode, self.dir, self.stage = mode,evidence,stage
        self.processes, self.tasks, self.rows = {}, [], []
        self.ready = asyncio.Event()
        self.scan_ready = asyncio.Event()
        self.scan_update = asyncio.Event()
        self.detector_ready = asyncio.Event()
        self.results = []
        self.samples = [clocks()]

    async def start(self, name):
        args=[self.mode]
        if name=='camera': args.append(str(self.stage))
        if name=='scan' and self.mode=='capture-approved':args.append(str(self.dir))
        script = HERE/'camera.sh' if name=='camera' else self.stage/(name+'.sh')
        if name=='detector': script=HERE.parent/'EXP_TARGET_019/detector.sh'
        process=await asyncio.create_subprocess_exec('bash',str(script),*args,
                env=dict(os.environ,EXP021_HOME=str(HERE),EXP021_STAGE=str(self.stage)),cwd=str(HERE.parents[2]),
                stdin=asyncio.subprocess.PIPE if name in ('policy','detector') else asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,limit=1<<20)
        self.processes[name]=process
        return process

    def task(self, coro):
        task=asyncio.create_task(coro)
        self.tasks.append(task)
        return task

    def scan_log(self, line, now):
        if line.startswith(EXP+'_SCAN_ROW '):
            row=json.loads(line.split(' ',1)[1])
            row['host_delivery_monotonic_ns']=now
            self.rows.append(row)
            self.scan_update.set()
            return False
        if line.startswith(EXP+'_SCAN_READY '):self.scan_ready.set()

    async def fixture_scans(self):
        templates=json.loads(REPLAY.read_bytes())['rows']
        for original in templates[:50]:
            # Exercise the causal clock association in software with the stored range values.
            row=dict(original, stamp_ns=time.time_ns()-100_000_000,receipt_ns=time.monotonic_ns(),
                     ros_now_ns=time.time_ns(),host_delivery_monotonic_ns=time.monotonic_ns())
            self.rows.append(row)
            self.scan_update.set()
            self.scan_ready.set()
            await asyncio.sleep(.1)
        return dict(rows=[{k:v for k,v in r.items() if k!='host_delivery_monotonic_ns'} for r in self.rows],
                    synthetic_retimed_replay=True,source=str(REPLAY.relative_to(HERE.parents[2])))

    async def observe(self):
        policy=await self.start('policy')
        def policy_ready(line, now):
            rec=shared['json_line'](line)
            if (rec.get('experiment'),rec.get('mode'),rec.get('event'))==(EXP,self.mode,'policy_ready'):
                save(self.dir/'warmup.json',rec)
                self.ready.set()
        self.task(lines(policy.stderr,self.dir/'policy.stderr',policy_ready))
        detector=await self.start('detector')
        def detector_ready(line, now):
            if shared['json_line'](line).get('event')=='detector_ready':self.detector_ready.set()
        self.task(lines(detector.stderr,self.dir/'detector.stderr',detector_ready))
        async def predict_chair(rgb, rec):
            detector.stdin.write(rgb)
            del rgb
            await detector.stdin.drain()
            detector.stdin.close()
            line=await detector.stdout.readline()
            received=time.monotonic_ns()
            item=json.loads(line)
            if item['input_rgb_sha256']!=rec['rgb8_sha256'] or item['mode']!=self.mode:
                raise ValueError('detector frame binding')
            save(self.dir/'detector.json', dict(sample=rec['sample'],received_monotonic_ns=received,
                 age_on_host_ms=(received-rec['v4l2_timestamp_ns'])/1e6,result=item))
        await asyncio.wait_for(asyncio.gather(self.ready.wait(),self.detector_ready.wait()),52)
        if self.mode=='fixture':
            scanout=self.task(self.fixture_scans())
        else:
            scan=await self.start('scan')
            self.task(lines(scan.stderr,self.dir/'scan.stderr',self.scan_log))
            async def scan_summary(): return json.loads(await scan.stdout.read())
            scanout=self.task(scan_summary())
        await asyncio.wait_for(self.scan_ready.wait(),26)
        cap=await self.start('camera')
        self.task(lines(cap.stderr,self.dir/'camera.stderr',lambda *unused:True))
        self.samples.append(clocks())
        previous_sequence=-1
        async def frames():
            nonlocal previous_sequence
            while True:
                header=await cap.stdout.readline()
                if not header: break
                rec=json.loads(header)
                index=len(self.results)+1
                if index>8 or rec['sample']!=index or rec['rgb_bytes']!=SIZE or rec['v4l2_sequence']<=previous_sequence:
                    raise ValueError('camera framing or order')
                previous_sequence=rec['v4l2_sequence']
                rgb=await cap.stdout.readexactly(SIZE)
                digest=hashlib.sha256(rgb).hexdigest()
                if digest!=rec['rgb8_sha256']: raise ValueError('camera transfer hash mismatch')
                if index==3:self.task(predict_chair(rgb,rec))
                policy.stdin.write(rgb)
                del rgb
                await policy.stdin.drain()
                prediction=json.loads(await policy.stdout.readline())
                delivery=time.monotonic_ns()
                if prediction['sample']!=index or prediction['input_rgb_sha256']!=digest:
                    raise ValueError('policy framing or transferred digest mismatch')
                camera=dict(rec, mode=self.mode,experiment=EXP,origin='v4l2_dequeue' if self.mode=='capture-approved' else 'generated_fixture',
                            width=640,height=480,fourcc='MJPG',rgb_encoding='RGB8',timestamp_clock='monotonic',timestamp_source='soe',timestamp_quantum_ns=1000)
                history=[]
                budget_end=rec['v4l2_timestamp_ns']+250_000_000
                while True:
                    self.scan_update.clear()
                    self.samples.append(clocks())
                    instant=time.monotonic_ns()
                    available=len(self.rows)
                    decision=evaluate(camera=camera,inference=prediction,scan={'rows':self.rows[:available]},
                             clock_samples=self.samples,decision_monotonic_ns=instant)
                    history.append(dict(decision_monotonic_ns=instant,available_scan_rows=available,
                               clock_sample_count=len(self.samples),numeric_time_checks_passed=decision['numeric_time_checks_passed'],
                               vetoes=decision['vetoes']))
                    remain=(budget_end-time.monotonic_ns())/1e9
                    if decision['numeric_time_checks_passed'] or remain<=0:break
                    try:await asyncio.wait_for(self.scan_update.wait(),remain)
                    except asyncio.TimeoutError:break
                if decision['publications'] or decision['report_decision']!='stop' or not decision['policy']['frame_bound_policy_valid']:
                    raise ValueError('report-only decision or model identity failed')
                record=dict(sample=index,camera=camera,inference=prediction,transfer_sha256=digest,received_inference_ns=delivery,
                            available_scan_rows=available,clock_samples=self.samples.copy(),evaluations=history,decision=decision)
                save(self.dir/('sample-%02d.json'%index),record)
                self.results.append(record)
            policy.stdin.close()
            if len(self.results)<3:detector.stdin.close()
            if await policy.stdout.read(1):raise ValueError('extra policy output')
        await asyncio.wait_for(frames(),15)
        scan_record=await asyncio.wait_for(scanout,14)
        save(self.dir/'scan.json',scan_record)
        exits={name:await asyncio.wait_for(p.wait(),15) for name,p in self.processes.items()}
        await asyncio.gather(*self.tasks)
        delivered=[{k:v for k,v in r.items() if k!='host_delivery_monotonic_ns'} for r in self.rows]
        if delivered!=scan_record['rows'] or (self.mode=='capture-approved' and not scan_record['physical_scan_passed']) or any(exits.values()):
            raise ValueError(f'incomplete scan or component exits {exits}')
        save(self.dir/'delivery.json',[r['host_delivery_monotonic_ns'] for r in self.rows])
        return exits

    async def close(self):
        for name in ('detector','policy'):
            p=self.processes.get(name)
            if p and p.stdin:p.stdin.close()
        for p in self.processes.values():
            if p.returncode is None:
                try:await asyncio.wait_for(p.wait(),35)
                except asyncio.TimeoutError:
                    p.kill()
                    await p.wait()
        await asyncio.gather(*self.tasks, return_exceptions=True)

async def main(mode):
    label='live' if mode=='capture-approved' else 'fixture'
    evidence=Path(tempfile.mkdtemp(prefix=label+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-',dir=str(HERE)))
    print(evidence,flush=True)
    physical=mode=='capture-approved'
    result=dict(experiment=EXP,mode=mode,start_utc=utc(),completed=False,publications=0)
    with tempfile.TemporaryDirectory() as scratch:
        stage=Path(scratch)
        session=Session(mode,evidence,stage)
        try:
            build(stage)
            hashed=lambda paths:{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
            save(evidence/'sources.json',dict(upstream=PINS,sources=hashed(HERE.glob('*')),assembled=hashed(stage.glob('*'))))
            if physical:
                save(evidence/'approval.json',dict(experiment=EXP,basis='standing stationary sensor authorization',operator_instruction=shared['AUTHORITY']))
                pre=shared['inspect_host']()
                save(evidence/'precheck.json',pre)
                if not pre['passed']:raise ValueError(f"host checks: {pre['checks']}")
            result['exits']=await session.observe()
            result['completed']=True
        except Exception as exc:
            result['error']=repr(exc)
        finally:
            await session.close()
            if physical:
                try:
                    post=shared['inspect_host']()
                    save(evidence/'postcheck.json',post)
                    if not post['passed']:result.update(completed=False,release_error=post['checks'])
                except Exception as exc:result.update(completed=False,release_error=repr(exc))
            result.update(decisions=len(session.results),timely_decisions=sum(x['decision']['numeric_time_checks_passed'] for x in session.results),scans=len(session.rows),end_utc=utc())
            save(evidence/'completion.json',result)
            print(json.dumps(result),flush=True)
    return 0 if result['completed'] else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('fixture','capture-approved'))
    raise SystemExit(asyncio.run(main(parser.parse_args().mode)))
