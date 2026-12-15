"""One stationary sensor fusion and report-only LeLaN experiment on limo003367."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import time

from evaluate import evaluate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXP = HERE.name
MODE = 'capture-approved'
RGB_BYTES = 640 * 480 * 3
AUTHORITY = ('ok good that is correct what is next , you must not wait for my approval. '
             'if there is no movement on the robot , you must autonomously conitue working on it. '
             'you must only ask me th watch over robot when you plan to comaand it to run or move')


def save(path, data):
    with path.open('x') as out:
        json.dump(data, out, allow_nan=False, separators=(',', ':'))
        out.write('\n')


def utc():
    return datetime.now(timezone.utc).isoformat()


def clocks():
    first = time.monotonic_ns()
    wall = time.time_ns()
    return dict(mono_before_ns=first, realtime_ns=wall, mono_after_ns=time.monotonic_ns())


def inspect_host():
    run, camera = runpy.run_path(str(HERE.parent/'EXP_GUI_013/preview_precheck.py'))['ownership']()
    scanner_helpers = runpy.run_path(str(HERE.parent/'EXP_SCAN_007/host_precheck.py'))
    scanner = scanner_helpers['scanner_identity'](Path('/dev/ydlidar'))
    targets = [Path(p).resolve(strict=True) for p in (scanner['tty'], scanner['usb_node'], '/dev/ttyTHS0')]
    owners = run('fuser', *map(str, targets), expected=(0, 1))
    conflicts = scanner_helpers['conflicting_containers'](targets)
    matches = [s for s in run('ps', '-eo', 'pid=,comm=').stdout.splitlines()
               if scanner_helpers['CONTROLLERS'].search(s)]
    active = run('systemctl', 'list-units', '--type=service', '--state=running', '--no-legend', '--no-pager',
                 'limo*', '*orbbec*', '*ydlidar*', '*teleop*', '*cmd*guard*', '*collision*').stdout.strip()
    branch = run('git', 'branch', '--show-current').stdout.strip()
    origin = run('git', 'remote', 'get-url', 'origin').stdout.strip()
    images = ['sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401',
              'sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa',
              'sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305']
    inspected = run('docker', 'image', 'inspect', '--format', '{{.Id}}', *images).stdout.splitlines()
    checks = dict(host=os.uname().nodename == 'limo003367', camera=camera['identity_ok'],
                  camera_free=camera['visible_owners_clear'], scanner_free=owners.returncode == 1 and
                  not owners.stdout.strip() and not owners.stderr.strip() and not conflicts,
                  scanner=(scanner['usb_port'],scanner['driver'],scanner['usb_vid'],scanner['usb_pid']) ==
                  ('1-2.4','cp210x','10c4','ea60'), controllers=not matches and not active,
                  images=inspected == images, workspace=Path(run('git','rev-parse','--show-toplevel').stdout.strip()) == ROOT
                  and origin == 'https://github.com/mahmoud-oscar-tofa/limo_nav.git' and branch == 'Mahmoud_Dev')
    return dict(passed=all(checks.values()), checks=checks, host=os.uname().nodename,
                boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(), branch=branch, origin=origin,
                head=run('git','rev-parse','HEAD').stdout.strip(), images=inspected, checked_utc=utc(),
                camera=camera, scanner=scanner, scanner_fuser=[owners.returncode, owners.stdout, owners.stderr],
                conflicting_containers=conflicts, processes=matches, active_services=active)


async def lines(reader, path, callback):
    with path.open('x') as out:
        while True:
            data = await reader.readline()
            if not data:
                break
            now = time.monotonic_ns()
            line = data.decode('utf-8', 'replace').rstrip()
            if callback(line, now) is not False:
                out.write(line + '\n')
                out.flush()


def json_line(line):
    if line.startswith('{'):
        try:
            return json.loads(line)
        except ValueError:
            pass
    return {}


async def transfer(src, dest):
    count, digest = 0, hashlib.sha256()
    try:
        while count < RGB_BYTES:
            part = await src.read(min(65536, RGB_BYTES-count))
            if not part:
                raise ValueError(f'camera sent {count} bytes')
            count += len(part)
            digest.update(part)
            dest.write(part)
            await dest.drain()
    finally:
        dest.close()
    return digest.hexdigest()


class Session:
    def __init__(self, directory, camera_program):
        self.camera_program = camera_program
        self.dir = directory
        self.processes = {}
        self.tasks = []

    async def start(self, name, *args):
        program = self.camera_program if name == 'camera' else name
        p = await asyncio.create_subprocess_exec('bash', str(HERE/(program+'.sh')), MODE, *args,
                cwd=str(ROOT), stdin=asyncio.subprocess.PIPE if name == 'policy' else asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=1<<20)
        self.processes[name] = p
        return p

    def task(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.append(task)
        return task

    async def observe(self):
        samples = [clocks()]
        loop = asyncio.get_running_loop()
        ready, prediction, first_scan, camera_meta = [loop.create_future() for _ in range(4)]
        rows, camera = [], {}
        updates = asyncio.Event()
        policy = await self.start('policy')

        def policy_log(line, now):
            rec = json_line(line)
            if (rec.get('experiment'), rec.get('mode'), rec.get('event')) == (EXP, MODE, 'policy_ready'):
                ready.set_result(rec)

        def policy_out(line, now):
            rec = json_line(line)
            if (rec.get('experiment'), rec.get('mode'), rec.get('event')) == (EXP, MODE, 'policy_prediction'):
                prediction.set_result((rec, now))

        self.task(lines(policy.stderr, self.dir/'policy.stderr', policy_log))
        self.task(lines(policy.stdout, self.dir/'policy.stdout', policy_out))
        save(self.dir/'warmup.json', await asyncio.wait_for(ready, 52))
        scanner = await self.start('scan', str(self.dir))

        def scan_log(line, now):
            if line.startswith('EXP_SHADOW_014_SCAN_ROW '):
                row = json.loads(line.split(' ', 1)[1])
                row['host_delivery_monotonic_ns'] = now
                rows.append(row)
                updates.set()
                return False
            if line.startswith('EXP_SHADOW_014_SCAN_READY '):
                first_scan.set_result(json.loads(line.split(' ', 1)[1]))

        scanlog = self.task(lines(scanner.stderr, self.dir/'scan.stderr', scan_log))
        async def scanner_report():
            data = await scanner.stdout.read()
            if not data:
                raise ValueError('empty scanner result')
            report = json.loads(data)
            save(self.dir/'scan.json', report)
            return report
        scanout = self.task(scanner_report())
        await asyncio.wait_for(first_scan, 26)
        cap = await self.start('camera')

        def camera_log(line, now):
            rec = json_line(line)
            if rec.get('experiment') == EXP and rec.get('mode') == MODE:
                if rec.get('event') == 'camera_timing' or 'rgb8_sha256' in rec:
                    if camera.get('receipt_unix_ns',rec.get('receipt_unix_ns')) != rec.get('receipt_unix_ns'):
                        raise ValueError('camera receipts disagree')
                    camera.update(rec)
                if 'rgb8_sha256' in camera and 'v4l2_flags' in camera and not camera_meta.done():
                    camera_meta.set_result(dict(camera))

        self.task(lines(cap.stderr, self.dir/'camera.stderr', camera_log))
        rgb, metadata, (inference, host_inference_ns) = await asyncio.wait_for(asyncio.gather(
            transfer(cap.stdout, policy.stdin), camera_meta, prediction), 12)
        if rgb != metadata['rgb8_sha256'] or rgb != inference['input_rgb_sha256'] or metadata['rgb_bytes'] != RGB_BYTES:
            raise ValueError('frame transfer digest/size mismatch')
        extra = self.task(cap.stdout.read(1))
        samples.append(clocks())
        decisions = []
        # At roughly 10 Hz a scan header can precede its callback by a complete turn.
        # Re-evaluate only on newly delivered data, up to 250 ms from camera observation.
        end = min(time.monotonic_ns(), metadata['receipt_monotonic_before_ns']) + 250_000_000
        while True:
            updates.clear()
            samples.append(clocks())
            bundle = dict(camera=metadata, inference=inference, scan={'rows':list(rows)},
                          clock_samples=list(samples), decision_monotonic_ns=time.monotonic_ns())
            report = evaluate(**bundle)
            decisions.append(dict(decision_monotonic_ns=bundle['decision_monotonic_ns'], available_rows=len(rows),
                                  numeric_time_checks_passed=report['numeric_time_checks_passed'], vetoes=report['vetoes']))
            remaining = (end-time.monotonic_ns())/1e9
            if report['numeric_time_checks_passed'] or remaining <= 0 or 'camera_observation_stale_or_future' in report['vetoes']:
                break
            try:
                await asyncio.wait_for(updates.wait(), remaining)
            except asyncio.TimeoutError:
                break
        save(self.dir/'bundle.json', bundle)
        save(self.dir/'decision.json', report)
        save(self.dir/'decision-history.json', decisions)
        save(self.dir/'transfer.json', dict(independent_rgb_sha256=rgb, bytes=RGB_BYTES,
             host_inference_delivery_ns=host_inference_ns))
        scan = await asyncio.wait_for(scanout, 25)
        await scanlog
        if await extra:
            raise ValueError('unexpected camera payload after one frame')
        exits = {name:await asyncio.wait_for(process.wait(), 12) for name,process in self.processes.items()}
        delivered = [{k:v for k,v in row.items() if k != 'host_delivery_monotonic_ns'} for row in rows]
        if scan['rows'] != delivered or not scan['physical_scan_passed'] or any(exits.values()):
            raise ValueError(f'scanner integrity or component exit failure: {exits}')
        return dict(component_exits=exits, total_scans=len(rows), snapshot_scans=len(bundle['scan']['rows']),
                    frame_bound_policy_valid=report['policy']['frame_bound_policy_valid'],
                    numeric_time_checks_passed=report['numeric_time_checks_passed'], report_decision=report['report_decision'],
                    publications=report['publications'])

    async def close(self):
        if 'policy' in self.processes and self.processes['policy'].stdin:
            self.processes['policy'].stdin.close()
        # Each component has its own in-container and host watchdog. Let it release its devices.
        for p in self.processes.values():
            if p.returncode is None:
                try:
                    await asyncio.wait_for(p.wait(), 42)
                except asyncio.TimeoutError:
                    p.kill()
                    await p.wait()
        results = await asyncio.gather(*self.tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result


async def main(camera_program):
    directory = Path(tempfile.mkdtemp(prefix=datetime.now(timezone.utc).strftime('live-%Y%m%dT%H%M%SZ-'),dir=str(HERE)))
    print(directory, flush=True)
    save(directory/'approval.json',dict(experiment=EXP, basis='Standing operator authorization for stationary work',
         operator_instruction=AUTHORITY, scope='Sensor and GPU only. No path to chassis actuation.', recorded_utc=utc()))
    pins = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir() if p.is_file()}
    save(directory/'local-sources.json',pins)
    session = Session(directory, camera_program)
    result = dict(start_utc=utc(), completed=False, camera_program=camera_program)
    try:
        pre = inspect_host()
        save(directory/'precheck.json', pre)
        if not pre['passed']:
            raise RuntimeError(f"host precheck failed {pre['checks']}")
        result.update(await session.observe())
        result['completed'] = True
    except Exception as exc:
        result['error'] = repr(exc)
    finally:
        try:
            await session.close()
        except Exception as exc:
            result.update(completed=False, cleanup_error=repr(exc))
        try:
            post = inspect_host()
            save(directory/'postcheck.json', post)
            if not post['passed']:
                result.update(completed=False, release_error=post['checks'])
        except Exception as exc:
            result.update(completed=False, release_error=repr(exc))
        result['end_utc'] = utc()
        save(directory/'completion.json', result)
        print(json.dumps(result), flush=True)
    return 0 if result['completed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--warm-camera', action='store_true', help='discard stale startup buffers before choosing one frame')
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main('camera_warm' if args.warm_camera else 'camera')))
