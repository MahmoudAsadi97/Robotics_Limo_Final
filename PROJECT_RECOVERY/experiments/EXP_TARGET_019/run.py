"""One private stationary camera frame fanned out in RAM to two prewarmed readers."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import runpy
import subprocess
import time

HERE = Path(__file__).resolve().parent
SHADOW = HERE.parent/'EXP_SHADOW_014'
ROOT = HERE.parents[2]
FIXTURE = '58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675'
NBYTES = 640*480*3
APPROVAL = SHADOW/'live-20261211T122108Z-lsk8wmja/approval.json'
CHECKPOINT = '654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48'
MODEL = '43449de95b7c7ccf81203966c61f482c57e9c3e40982603af84bd728e08be5bc'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x') as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write('\n')


def source_pins():
    camera = ['camera_prepare.py','camera_timing.h','camera_warm.sh','camera_warm.h','warm_prepare.py']
    paths = ([HERE/name for name in ('run.py','detect.py','detector.sh','procedure.md')] +
             [SHADOW/name for name in camera+['policy.py','policy.sh']] +
             [ROOT/'testing/evaluation/replay_stationary.py', HERE.parent/'EXP_VLA_006/compute.py',
              HERE.parent/'EXP_GUI_013/preview_precheck.py', HERE.parent/'EXP_SCAN_007/host_precheck.py'] +
             [ROOT/'code/edge_benchmark'/name for name in ('lelan_baseline.py','lelan_hybrid.py')])
    return {str(p.relative_to(ROOT)):sha(p) for p in paths}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def precheck():
    run, device = runpy.run_path(str(HERE.parent/'EXP_GUI_013/preview_precheck.py'))['ownership']()
    branch = run('git','-C',str(ROOT),'branch','--show-current').stdout.strip()
    checks = dict(host=os.uname().nodename=='limo003367', branch=branch=='Mahmoud_Dev',
                  identity=device['identity_ok'] and device['usb_port']=='1-3.2',
                  visible_owners_clear=device['visible_owners_clear'])
    return dict(passed=all(checks.values()),checks=checks,camera=device)


async def diagnostic(stderr, path, ready=None, event=None):
    records = []
    with path.open('xb') as log:
        async for line in stderr:
            received = time.monotonic_ns()
            log.write(line)
            try:
                entry = json.loads(line)
            except (json.JSONDecodeError,UnicodeDecodeError):
                continue
            if isinstance(entry,dict):
                records.append((received,entry))
                if ready and entry.get('event')==event and not ready.done():
                    ready.set_result(True)
    if ready and not ready.done():
        ready.set_exception(RuntimeError('worker exited before '+event+'; see '+path.name))
    return records


async def answer(stdout):
    line = await stdout.readline()
    delivery = time.monotonic_ns()
    record = json.loads(line)
    check(not (await stdout.read()).strip(), 'extra inference result')
    return delivery, record


async def send(stream, raw):
    stream.write(raw)
    await stream.drain()
    stream.close()
    await stream.wait_closed()


async def collect(mode, out):
    live = mode=='capture-approved'
    pins = source_pins()
    write(out/'source-sha256.json',pins)
    if live:
        fixture = json.loads((HERE/'fixture/result.json').read_text())
        check(fixture['passed'] and fixture['mode']=='fixture' and fixture['rgb_sha256']==FIXTURE
              and json.loads((HERE/'fixture/source-sha256.json').read_text())==pins,
              'current dual-worker fixture required')
        check(not (HERE/'physical-attempt.json').exists(), 'one camera attempt already claimed')
        auth=json.loads(APPROVAL.read_text())
        check(auth['basis']=='Standing operator authorization for stationary work', 'stationary authorization missing')
    children = []
    drains = []
    pipe = asyncio.subprocess.PIPE
    async def launch(script, stdin):
        p = await asyncio.create_subprocess_exec('bash', str(script), mode, stdin=stdin, stdout=pipe,stderr=pipe)
        children.append(p)
        return p
    try:
        # Keep worker startup and timings separate from the single camera exposure.
        workers = await asyncio.gather(launch(SHADOW/'policy.sh',pipe),launch(HERE/'detector.sh',pipe))
        readiness = []
        answers = []
        for name,proc in zip(('policy','detector'),workers):
            ready = asyncio.get_running_loop().create_future()
            readiness.append(ready)
            drains.append(asyncio.create_task(diagnostic(proc.stderr,out/(name+'.stderr'),ready,name+'_ready')))
            answers.append(asyncio.create_task(answer(proc.stdout)))
        await asyncio.wait_for(asyncio.gather(*readiness),40)
        if live:
            gate = precheck()
            write(out/'precheck.json',gate)
            check(gate['passed'], 'camera identity or ownership gate failed')
            write(HERE/'physical-attempt.json',dict(run=out.name,approval_sha256=sha(APPROVAL),
                                                   proposal_sha256=sha(HERE/'procedure.md')))
        cam = await launch(SHADOW/'camera_warm.sh',asyncio.subprocess.DEVNULL)
        diagnostics = asyncio.create_task(diagnostic(cam.stderr,out/'camera.stderr'))
        drains.append(diagnostics)
        raw = await asyncio.wait_for(cam.stdout.readexactly(NBYTES),18)
        host_read = time.monotonic_ns()
        digest = hashlib.sha256(raw).hexdigest()
        check((digest==FIXTURE)==(not live),'source kind disagrees with host frame')
        await asyncio.gather(*(send(proc.stdin,raw) for proc in workers))
        del raw
        check(not await cam.stdout.read(1), 'camera sent extra bytes')
        result = await asyncio.wait_for(asyncio.gather(*answers),20)
        camera_events = await diagnostics
        code = await asyncio.gather(*(p.wait() for p in children))
        check(code==[0,0,0],'component exit codes '+str(code))
        await asyncio.gather(*drains)
        policy_delivery, policy = result[0]
        detector_delivery, detector = result[1]
        write(out/'policy.json',policy)
        write(out/'detector.json',detector)
        final_events = [(t,row) for t,row in camera_events if 'rgb8_sha256' in row]
        time_events = [row for t,row in camera_events if row.get('event')=='camera_timing']
        check(len(final_events)==len(time_events)==1,'expected one timed camera frame')
        receipt, cm = final_events[0]
        timing = time_events[0]
        check(cm['mode']==mode and cm['fourcc']=='MJPG' and cm['rgb_encoding']=='RGB8'
              and [cm['height'],cm['width'],cm['rgb_bytes']]==[480,640,NBYTES], 'wrong camera format')
        check(all(value==digest for value in (cm['rgb8_sha256'],policy['input_rgb_sha256'],
              detector['input_rgb_sha256'])),'same-frame binding failed')
        check(timing['origin']==('v4l2_dequeue' if live else 'generated_fixture') and timing['mode']==mode
              and timing['timestamp_clock']=='monotonic' and timing['timestamp_source']=='soe','camera clock/identity')
        check(policy['prompt']=='chair' and policy['mode']==mode and policy['checkpoint_sha256']==CHECKPOINT
              and len(policy['actions'])==24 and all(len(a)==2 and all(math.isfinite(x) for x in a)
              for a in policy['actions']), 'invalid LeLaN provenance or actions')
        check(detector['mode']==mode and detector['model_sha256']==MODEL and detector['output']['class_id']==56,
              'invalid detector provenance')
        src = timing['v4l2_timestamp_ns']
        selected = [row for t,row in camera_events if row.get('event')=='camera_warm_buffer' and row.get('selected')]
        if live:
            check(len(selected)==1 and selected[0]['ordinal']>1 and selected[0]['sequence']==timing['v4l2_sequence']
                  and 0<=selected[0]['age_ns']<=70_000_000,'warm buffer identity/age')
        stamps = dict(camera_dequeue=timing['receipt_monotonic_after_ns'],host_rgb=host_read,
                      policy_finished=policy['policy_finished_monotonic_ns'],policy_available=policy_delivery,
                      detector_finished=detector['finished_monotonic_ns'],detector_available=detector_delivery,
                      camera_digest_available=receipt,all_outputs_available=max(receipt,policy_delivery,detector_delivery))
        check(min(stamps.values())>=src,'monotonic clock mismatch')
        count = detector['output']['counts']['0.50']
        return dict(passed=True,mode=mode,experiment='EXP_TARGET_019',rgb_sha256=digest,bytes=NBYTES,
                    camera=cm,time_source=timing,warm_selected=selected,
                    source_to_event_ms={k:(v-src)/1e6 for k,v in stamps.items()},event_monotonic_ns=stamps,
                    class_counts=detector['output']['counts'],primary_threshold=.50,
                    primary_outcome='multiple_candidates' if count>1 else
                    ('one_unverified_candidate' if count else 'no_candidate_evidence'),
                    ground_truth='unknown',log_only=True,component_exit_codes=code)
    finally:
        for proc in children:
            if proc.stdin and not proc.stdin.is_closing():
                proc.stdin.close()
        for proc in children:
            if proc.returncode is None:
                try:
                    await asyncio.wait_for(proc.wait(),10)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
        if live and (out/'precheck.json').exists():
            write(out/'postcheck.json',precheck())


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('fixture','capture-approved'))
    parser.add_argument('directory',type=Path)
    args=parser.parse_args()
    output=(HERE/args.directory).resolve()
    check(output.parent==HERE and ((output.name.startswith('fixture') and args.mode=='fixture') or
          (output.name.startswith('live-') and args.mode=='capture-approved')),'invalid output directory')
    output.mkdir()
    try:
        report=asyncio.run(asyncio.wait_for(collect(args.mode,output),85))
        if args.mode=='capture-approved':
            check(json.loads((output/'postcheck.json').read_text())['passed'],'ownership postcheck failed')
    except Exception as exc:
        report=dict(passed=False,experiment='EXP_TARGET_019',mode=args.mode,error=f'{type(exc).__name__}: {exc}')
    report['completed_utc']=datetime.now(timezone.utc).isoformat()
    write(output/'result.json',report)
    print(json.dumps({k:report[k] for k in ('passed','mode','class_counts','source_to_event_ms','error') if k in report}))
    raise SystemExit(0 if report['passed'] else 1)
