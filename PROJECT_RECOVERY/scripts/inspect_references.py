"""Verify the five supplied reference files and re-score saved, historical data offline."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import shutil
import stat
import statistics
import tempfile
import zipfile

CATALOG = Path(__file__).resolve().parents[1] / 'evidence/references/sources.json'
HISTORICAL_ROOT = 'Labo_ROS_Mahmoud_Tofa_Oscar/'


def verify(source_dir, catalog):
    for entry in catalog.values():
        path = source_dir / entry['filename']
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if path.stat().st_size != entry['bytes'] or digest.hexdigest() != entry['sha256']:
            raise ValueError('Source file differs from the inventory: {}'.format(path.name))
        if 'zip_entries' in entry:
            with zipfile.ZipFile(path) as archive:
                bad_member = archive.testzip()
                if bad_member is not None:
                    raise ValueError('CRC error in {}: {}'.format(path.name, bad_member))


def extract(source_dir, catalog, parent):
    parent = parent.resolve(strict=True)
    if not parent.is_dir() or any((p / '.git').exists() for p in (parent, *parent.parents)):
        raise ValueError('Choose an existing extraction parent outside Git checkouts.')
    # mkdtemp creates a user-private directory even in a shared temporary parent.
    dest = Path(tempfile.mkdtemp(prefix='limo-nav-reference-review-', dir=str(parent)))
    for key, entry in catalog.items():
        source = source_dir / entry['filename']
        if 'zip_entries' not in entry:
            shutil.copyfile(source, dest / source.name)
            continue
        with zipfile.ZipFile(source) as archive:
            for info in archive.infolist():
                path = PurePosixPath(info.filename)
                if path.is_absolute() or '..' in path.parts or '\\' in info.filename:
                    raise ValueError('Unsafe ZIP member path in {}'.format(source.name))
                excluded = {'.git', '.cup-cpu', '__pycache__'}
                if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16) or excluded.intersection(path.parts):
                    continue
                target = dest / key / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as reader, target.open('xb') as writer:
                    shutil.copyfileobj(reader, writer)
    return dest


def analyze(backup):
    timing, scenes = [], []
    with zipfile.ZipFile(backup) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith(HISTORICAL_ROOT + 'saved_image_test/jetson-timing-') and name.endswith('.zip'):
                with zipfile.ZipFile(io.BytesIO(archive.read(name))) as run:
                    summary = json.loads(run.read('summary.json'))
                    records = csv.DictReader(run.read('latencies.csv').decode().splitlines())
                    values = sorted(float(record['latency_ms']) for record in records)
                if len(values) != 600 or not all(math.isfinite(x) and x > 0 for x in values):
                    raise ValueError('Invalid historical detector timings')
                index = .95 * (len(values) - 1)
                low = math.floor(index)
                p95 = values[low] + (values[math.ceil(index)] - values[low]) * (index - low)
                mean = statistics.mean(values)
                timing.append(dict(run=PurePosixPath(name).name, samples=len(values),
                                   mean_ms=round(mean, 6), p95_ms=round(p95, 6),
                                   reciprocal_mean_hz=round(1000 / mean, 6), scope=summary['scope']))
            if not name.startswith(HISTORICAL_ROOT + 'Mahmoud_Files/limo_nav/results/cup-') or not name.endswith('/labels.json'):
                continue
            folder = name.rsplit('/', 1)[0]
            label = json.loads(archive.read(name))
            scan = json.loads(archive.read(folder + '/scan.json'))
            ranges = scan['ranges_m']
            valid = [v for v in ranges if v is not None and math.isfinite(v) and scan['range_min'] <= v <= scan['range_max']]
            skew = abs(label['camera']['stamp_ns'] - scan['stamp_ns']) / 1e6
            if not math.isclose(skew, label['timestamp_difference_ms'], abs_tol=0.001):
                raise ValueError('Inconsistent saved sensor timestamps in ' + folder)
            scenes.append(dict(scene='/'.join(folder.split('/')[-2:]), target=label['expected']['cup'],
                               rgb_scan_skew_ms=round(skew, 6), valid_ranges=len(valid), beams=len(ranges)))
    return dict(historical_detector_runs=timing, historical_stationary_cup_samples=scenes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_dir', type=Path, help='directory containing the five original files')
    parser.add_argument('--extract-under', type=Path, help='unpack regular files in a fresh private directory under this parent')
    args = parser.parse_args()
    catalog = json.loads(CATALOG.read_text())
    try:
        verify(args.source_dir, catalog)
        result = analyze(args.source_dir / catalog['backup']['filename'])
        if args.extract_under:
            result['extracted_to'] = str(extract(args.source_dir, catalog, args.extract_under))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, zipfile.BadZipFile, KeyError) as error:
        parser.exit(1, 'Reference check failed: {}\n'.format(error))


if __name__ == '__main__':
    main()
