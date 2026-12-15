"""One camera-only descriptor run per invocation, preserving raw metadata and USB sysfs samples."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import statistics
import subprocess
import tempfile
import threading
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
IMAGE='sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401'
USB=Path('/sys/bus/usb/devices/1-3.2')
INTERFACE=Path('/sys/bus/usb/devices/1-3.2:1.1')
AUTHORITY='ok good that is correct what is next , you must not wait for my approval. if there is no movement on the robot , you must autonomously conitue working on it. you must only ask me th watch over robot when you plan to comaand it to run or move'


def save(path, data):
    with path.open('x') as out: json.dump(data,out,indent=2,allow_nan=False);out.write('\n')


def hashfile(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def telemetry():
    return dict(monotonic_ns=time.monotonic_ns(), urbnum=int((USB/'urbnum').read_text()),
                bAlternateSetting=int((INTERFACE/'bAlternateSetting').read_text(),16))


def metrics(rows):
    data=[r for r in rows if r['event']=='buffer']
    tagged=[r for r in data if r['flags']&0xe000==0x2000 and r['flags']&0x70000==0x10000 and r['timestamp_ns']>0]
    ages=[(r['receive_monotonic_ns']-r['timestamp_ns'])/1e6 for r in tagged]
    usable=[r for r in tagged if r['payload_candidate'] and 0 <= r['receive_monotonic_ns']-r['timestamp_ns'] <= 200_000_000]
    span=(data[-1]['receive_monotonic_ns']-data[0]['receive_monotonic_ns'])/1e9 if len(data)>1 else None
    summary=dict(buffers=len(data),monotonic_soe=len(tagged),valid_mjpeg_marker_count=sum(r['payload_candidate'] for r in data),
                 sequence_first=data[0]['sequence'] if data else None,sequence_last=data[-1]['sequence'] if data else None,
                 sequence_gaps=sum(b['sequence']!=a['sequence']+1 for a,b in zip(data,data[1:])),
                 receive_hz=(len(data)-1)/span if span else None,
                 source_age_ms=dict(min=min(ages),median=statistics.median(ages),max=max(ages)) if ages else None,
                 fresh_soe_candidates_within_200ms=len(usable),source_age_below_250ms=sum(0<=a<250 for a in ages))
    return summary


def main(profile):
    folder=Path(tempfile.mkdtemp(prefix=datetime.now(timezone.utc).strftime('live-%Y%m%dT%H%M%SZ-')+profile+'-',dir=HERE))
    owner=runpy.run_path(str(HERE.parent/'EXP_GUI_013/preview_precheck.py'))['ownership']; run,pre=owner()
    branch=run('git','branch','--show-current').stdout.strip();host=os.uname().nodename
    tools=('stream.c','mock.c','isolated.py','run.sh','run_profile.py');local={n:hashfile(HERE/n) for n in tools}
    fixture=HERE/'fixture';manifest=json.loads((fixture/'verified.json').read_text()); prof=json.loads((HERE.parent/'EXP_RGB_003/run-20261211T105739Z-f4y0szgr/cached-usb-formats.json').read_text())
    sz,hz={'vga30':('640x480',30),'vga15':('640x480',15),'qvga30':('320x240',30)}[profile]
    identity=(pre['identity_ok'] and pre['visible_owners_clear'] and pre['usb_port']=='1-3.2' and
              hashfile(USB/'descriptors')==prof['sha256'] and hz in prof['selected_advertised_fps']['MJPEG'][sz])
    procs=run('ps','-eo','comm=').stdout.splitlines();active=[p for p in procs if p.strip() in {'limo_base','limo_base_node','v4l2_camera','usb_cam','orbbec_camera','ydlidar_ros2_dr','cmd_vel_guard','twist_mux','collision_monit'}]
    units=run('systemctl','list-units','--type=service','--state=running','--no-legend','--no-pager','limo*','*orbbec*','*ydlidar*','*teleop*','*cmd*guard*','*collision*').stdout.strip()
    checks=dict(identity=identity,robot=(host=='limo003367' and (os.environ.get('SSH_CONNECTION') or os.environ.get('SSH_CLIENT')) is not None),
                private_worktree=(branch=='Mahmoud_Dev' and Path(run('git','rev-parse','--show-toplevel').stdout.strip())==ROOT),
                image=run('docker','image','inspect','--format','{{.Id}}',IMAGE).stdout.strip()==IMAGE,
                no_active_controllers=not(active or units),fixture=(manifest['source_sha256']==local and manifest['passed'] and
                    hashfile(fixture/(profile+'.jsonl'))==manifest['fixture_sha256'][profile]), free_space=shutil.disk_usage(folder).free>2**20)
    save(folder/'precheck.json',dict(host=host,branch=branch,checks=checks,device=pre,unit_matches=units,process_matches=active,
                                    git_head=run('git','rev-parse','HEAD').stdout.strip(),image=IMAGE,source_sha256=local,
                                    authorization=AUTHORITY,scope='Dabai metadata only; zero chassis actuation; no saved pixels',profile=profile))
    if not all(checks.values()):raise RuntimeError('precheck failed '+str(checks))
    samples=[];done=threading.Event()
    def monitor():
        while not done.is_set():
            try:samples.append(telemetry())
            except OSError as err:samples.append(dict(monotonic_ns=time.monotonic_ns(),error=str(err)))
            done.wait(.1)
    thread=threading.Thread(target=monitor);thread.start();start=time.monotonic()
    try:
        out=subprocess.run(['bash',str(HERE/'run.sh'),'capture-approved',profile],capture_output=True,timeout=14)
        (folder/'stream.jsonl').write_bytes(out.stdout);(folder/'stream.stderr').write_bytes(out.stderr)
    finally:
        done.set();thread.join(timeout=2);elapsed=time.monotonic()-start
        save(folder/'usb-counters.json',samples);_,post=owner();save(folder/'postcheck.json',post)
    rows=[json.loads(line) for line in out.stdout.splitlines()];summary=metrics(rows)
    summary.update(profile=profile,wrapper_exit=out.returncode,elapsed_s=elapsed,profile_event=next((r for r in rows if r['event']=='profile'),None),
                   cleanup=next((r for r in rows if r['event']=='closed'),None),visible_device_release=post['visible_owners_clear'],
                   alternate_settings=sorted({s['bAlternateSetting'] for s in samples if 'bAlternateSetting' in s}),
                   urb_first=samples[0].get('urbnum') if samples else None,urb_last=samples[-1].get('urbnum') if samples else None)
    save(folder/'summary.json',summary);print(json.dumps(dict(path=folder.name,**summary),allow_nan=False))
    return int(out.returncode!=0 or not post['visible_owners_clear'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('profile',choices=('vga30','vga15','qvga30'))
    raise SystemExit(main(parser.parse_args().profile))
