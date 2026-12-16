#!/usr/bin/env python3
"""Record every scene of a demo list with code/demonstrations/record_demo.sh and the scripted demonstrator.

    python3 simulation/collect_demos.py ~/sim-work/demos.json ~/sim-work/demos [--limit 2]

Run it on the host with the simulation up. Resumable: scenes already in index.csv are skipped. A failed
scene is moved to rejected/ and tried once more; it never enters the index.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, LIMO_STACK='limo-nav', LIMO_NETWORK='limo_sim_ros', LIMO_DISCOVERY='172.31.250.2:11811',
           ROS_DOMAIN_ID='97', LIMO_SIM='1')


def indexed(demos):
    path = demos / 'index.csv'
    return {r['trajectory_id'] for r in csv.DictReader(path.open())} if path.exists() else set()


def drop(demos, name):
    """Take a bad recording out of the index and set it aside."""
    path = demos / 'index.csv'
    if path.exists():
        lines = path.read_text().splitlines()
        path.write_text('\n'.join(l for l in lines if l.split(',')[0] != name) + '\n')
    if (demos / name).exists():
        (demos / 'rejected').mkdir(exist_ok=True)
        shutil.move(str(demos / name), str(demos / 'rejected' / f'{name}-{int(time.time())}'))


def record(scene, demos, work):
    (work / 'scene.json').write_text(json.dumps(scene))
    result = work / f"{scene['id']}.json"
    if result.exists():
        result.unlink()
    with (work / f"{scene['id']}.record.log").open('w') as log:
        # own process group with default SIGINT: the signal below is the Ctrl+C a person would press
        recorder = subprocess.Popen(
            ['bash', str(REPO / 'code/demonstrations/record_demo.sh'), scene['id'], scene['group'], scene['prompt']],
            env=dict(ENV, DEMOS=str(demos), MAX_SECONDS='240', USE_SIM_TIME='1'), stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        drive = subprocess.run(
            ['bash', str(REPO / 'code/run_in_stack.sh'), 'simulation/expert.py', '/out/scene.json',
             f"/out/{scene['id']}.json"], env=dict(ENV, OUT=str(work)), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        os.killpg(recorder.pid, signal.SIGINT)
        try:
            recorder.wait(timeout=40)
        except subprocess.TimeoutExpired:
            os.killpg(recorder.pid, signal.SIGTERM)
            recorder.wait()
    if not result.exists():
        print(drive.stdout[-600:], flush=True)
        return False
    print(result.read_text().strip(), flush=True)
    return json.loads(result.read_text())['good'] and scene['id'] in indexed(demos)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('scenes', type=Path)
    p.add_argument('demos', type=Path)
    p.add_argument('--limit', type=int)
    a = p.parse_args()
    work = a.demos / 'work'
    work.mkdir(parents=True, exist_ok=True)
    failed = []
    for scene in json.loads(a.scenes.read_text())[:a.limit]:
        if scene['id'] in indexed(a.demos):
            continue
        for _ in range(2):
            if record(scene, a.demos.resolve(), work.resolve()):
                break
            drop(a.demos, scene['id'])
        else:
            failed.append(scene['id'])
        if subprocess.run(['docker', 'inspect', 'limo_sim'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            sys.exit('the simulation is no longer running')
    print(f'{len(indexed(a.demos))} demonstrations in {a.demos / "index.csv"}; failed: {failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
