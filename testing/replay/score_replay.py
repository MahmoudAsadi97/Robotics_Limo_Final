"""Join saved camera labels, YOLO evidence, LeLaN horizons and scans in a local file replay."""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import zipfile

from replay_gate import Limits, ReplayGate


RECOVERY = Path(__file__).resolve().parents[2] / 'PROJECT_RECOVERY'
RESULTS = 'Labo_ROS_Mahmoud_Tofa_Oscar/Mahmoud_Files/limo_nav/results/'


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def unique_rows(rows, field):
    indexed = {row[field]: row for row in rows}
    if len(rows) != len(indexed):
        raise ValueError('Duplicate {} breaks source association'.format(field))
    return indexed


def score(archive_path, predictions_path, detector_path, config_path):
    expected = json.loads((RECOVERY / 'evidence/references/sources.json').read_text())['backup']['sha256']
    if digest(archive_path) != expected:
        raise ValueError('Unexpected backup SHA-256')
    limits = Limits(**json.loads(config_path.read_text()))
    predictions = unique_rows(json.loads(predictions_path.read_text()), 'source_member')
    detections = unique_rows(json.loads(detector_path.read_text())['samples'], 'scene')
    rows = []
    counterfactual = None
    with zipfile.ZipFile(archive_path) as archive:
        frame_paths = sorted(n for n in archive.namelist() if n.startswith(RESULTS + 'cup-') and n.endswith('/frame.jpg'))
        if set(predictions) != set(frame_paths):
            raise ValueError('Predictions must cover exactly the archived cup frames')
        for filename in frame_paths:
            folder = filename.rsplit('/', 1)[0]
            scene = folder[len(RESULTS):]
            rgb_hash = hashlib.sha256(archive.read(filename)).hexdigest()
            label = json.loads(archive.read(folder + '/labels.json'))
            scan = json.loads(archive.read(folder + '/scan.json'))
            detection = detections.pop(scene)
            pred = predictions[filename]
            prompt = label['prompts']['cup']
            expected_side = label['expected']['cup']
            if (pred['image_sha256'] != rgb_hash or detection['frame_sha256'] != rgb_hash or
                    pred['prompt'] != prompt or pred['mirrored'] is not False or
                    detection['target'] != 'cup' or detection['expected'] != expected_side or
                    pred['archive_label'] != expected_side):
                raise ValueError('Image, prompt, or label mismatch for ' + scene)
            stamp = label['camera']['stamp_ns']
            # Replay time is the later recorded sensor stamp, not the current wall clock.
            # The policy is explicitly associated with the source frame, not timestamped live.
            annotated = [] if expected_side == 'absent' else [dict(name='cup', side=expected_side)]
            case = dict(now_ns=max(stamp, scan['stamp_ns']), camera_ns=stamp, policy_ns=stamp, scan=scan,
                        prompt=prompt, actions=pred['actions'], candidates=annotated,
                        exclusive_source=True, emergency_stop=False)
            manual = ReplayGate(limits).evaluate(**case)
            # Detector supplies only the best bearing. Human annotation establishes object count;
            # this combination estimates gating losses without claiming live instance resolution.
            if detection['predicted'] == 'absent' or detection['predicted'] != expected_side:
                case['candidates'] = [] if not annotated else None
            verdict = ReplayGate(limits).evaluate(**case)
            rows.append(dict(scene=scene, image_sha256=rgb_hash, scan_ns=scan['stamp_ns'], camera_ns=stamp,
                             prompt=prompt, archive_label=expected_side, detector_bearing=detection['predicted'],
                             proposed_first_pair=pred['actions'][0], annotation_only=manual,
                             annotation_and_detector=verdict))
            if counterfactual is None and expected_side == 'center' and detection['predicted'] == 'center':
                counterfactual = (scene, copy.deepcopy(case))
        if detections:
            raise ValueError('Unmatched detector rows')
    # Distinct controlled fault injection. Only the diagnostic pair and obstacle ray are replaced.
    if counterfactual is None:
        raise ValueError('No confirmed center frame for the predeclared counterfactual')
    source_scene, positive = counterfactual
    positive['actions'] = [[0.08, 0.0] for _ in range(24)]
    gate = ReplayGate(limits)
    clear = gate.evaluate(**positive)
    blocked = copy.deepcopy(positive)
    scan = blocked['scan']
    scan['ranges_m'][round(-scan['angle_min'] / scan['angle_increment'])] = 0.25
    obstruction = gate.evaluate(**blocked)
    restored = gate.evaluate(**positive)
    if (clear['decision'], obstruction['reason'], restored['reason']) != ('pass', 'lidar_stop', 'lidar_stop'):
        raise ValueError('Counterfactual sequence failed its expected outcomes')
    return dict(experiment='EXP_SAFETY_REPLAY_001', backup_sha256=expected,
                predictions_sha256=digest(predictions_path), detector_results_sha256=digest(detector_path),
                config_sha256=digest(config_path), scored_frames=rows,
                synthetic_fault_injection=dict(source_scene=source_scene,
                                               clear=clear, blocked=obstruction, clear_again=restored))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup', type=Path)
    parser.add_argument('--predictions', type=Path, default=RECOVERY / 'experiments/EXP_EDGE_20261211_LELAN/historical-cup/predictions.json')
    parser.add_argument('--detector', type=Path, default=RECOVERY / 'experiments/EXP_CUP_REPLAY_001/results.json')
    parser.add_argument('--config', type=Path, default=RECOVERY / 'config/safety.example.json')
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.backup, args.predictions, args.detector, args.config), indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as error:
        parser.exit(1, 'Replay failed: {}\n'.format(error))
